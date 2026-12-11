import { create } from "zustand";
import { chatApi, draftsApi, ocrApi } from "../api/endpoints";
import type {
  BatchTaskResponse,
  ChatMessage,
  DraftUpdateRequest,
  OcrTask,
  OrderDetail,
  SourceBbox,
} from "../types";

export type AssistantMode = "floating-closed" | "floating-open" | "fullscreen";
export type InputTab = "chat" | "ocr" | "excel";

function newIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `idem-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

interface AssistantState {
  mode: AssistantMode;
  activeInputTab: InputTab;
  activeSessionId: string | null;
  messages: ChatMessage[];
  chatInputText: string;
  ocrTask: OcrTask | null;
  ocrImageUrl: string | null;
  selectedItemLineNo: number | null;
  activeBbox: SourceBbox | null;
  currentDraft: OrderDetail | null;
  draftIdempotencyKey: string | null;
  isSending: boolean;
  isUploadingOcr: boolean;
  isPatchingDraft: boolean;
  isSubmitting: boolean;
  ordersRefreshToken: number;
  latestSubmittedOrderId: string | null;
  activeBatchTask: BatchTaskResponse | null;

  setMode: (mode: AssistantMode) => void;
  setActiveInputTab: (tab: InputTab) => void;
  setChatInputText: (text: string) => void;
  setSelectedItemLineNo: (lineNo: number | null, bbox?: SourceBbox | null) => void;
  setActiveBatchTask: (batch: BatchTaskResponse | null) => void;

  ensureSession: () => Promise<string>;
  startNewSession: (title?: string, initialPrompt?: string) => Promise<void>;
  loadLatestSession: () => Promise<void>;
  sendChatMessage: (content?: string) => Promise<OrderDetail>;

  uploadOcrFile: (file: File) => Promise<OcrTask>;
  applyOcrToDraft: (taskId?: string) => Promise<OrderDetail>;

  patchCurrentDraft: (patch: DraftUpdateRequest) => Promise<OrderDetail>;
  submitCurrentDraft: (overQuotaReason?: string | null) => Promise<OrderDetail>;
  triggerOrdersRefresh: (submittedOrderId?: string) => void;
  reset: () => void;
}

export const useAssistantStore = create<AssistantState>((set, get) => ({
  mode: "floating-closed",
  activeInputTab: "chat",
  activeSessionId: null,
  messages: [],
  chatInputText: "",
  ocrTask: null,
  ocrImageUrl: null,
  selectedItemLineNo: null,
  activeBbox: null,
  currentDraft: null,
  draftIdempotencyKey: null,
  isSending: false,
  isUploadingOcr: false,
  isPatchingDraft: false,
  isSubmitting: false,
  ordersRefreshToken: 0,
  latestSubmittedOrderId: null,
  activeBatchTask: null,

  setMode(mode) {
    set({ mode });
  },

  setActiveInputTab(tab) {
    set({ activeInputTab: tab });
  },

  setChatInputText(text) {
    set({ chatInputText: text });
  },

  setSelectedItemLineNo(lineNo, bbox = null) {
    set({ selectedItemLineNo: lineNo, activeBbox: bbox || null });
  },

  setActiveBatchTask(batch) {
    set({ activeBatchTask: batch });
  },

  async ensureSession() {
    const existing = get().activeSessionId;
    if (existing) return existing;
    const session = await chatApi.createSession("新提单会话");
    set({
      activeSessionId: session.id,
      messages: session.messages || [],
      currentDraft: session.draft || get().currentDraft,
    });
    return session.id;
  },

  async startNewSession(title = "新提单会话", initialPrompt = "") {
    const prevUrl = get().ocrImageUrl;
    if (prevUrl) URL.revokeObjectURL(prevUrl);
    const session = await chatApi.createSession(title);
    set({
      activeSessionId: session.id,
      messages: session.messages || [],
      chatInputText: initialPrompt,
      currentDraft: null,
      draftIdempotencyKey: null,
      ocrTask: null,
      ocrImageUrl: null,
      selectedItemLineNo: null,
      activeBbox: null,
    });
  },

  async loadLatestSession() {
    const session = await chatApi.getLatestSession();
    set({
      activeSessionId: session.id,
      messages: session.messages || [],
      currentDraft: session.draft || null,
      draftIdempotencyKey: session.draft ? newIdempotencyKey() : null,
    });
  },

  async sendChatMessage(contentArg) {
    const content = (contentArg ?? get().chatInputText).trim();
    if (!content) {
      throw new Error("请输入提单指令");
    }
    set({ isSending: true });
    try {
      const sessionId = await get().ensureSession();
      const turn = await chatApi.sendMessage(sessionId, content);
      const prevDraftId = get().currentDraft?.id;
      const nextKey =
        prevDraftId === turn.draft.id && get().draftIdempotencyKey
          ? get().draftIdempotencyKey
          : newIdempotencyKey();

      set({
        activeSessionId: turn.session.id,
        messages: turn.session.messages || [],
        chatInputText: contentArg ? get().chatInputText : "",
        currentDraft: turn.draft,
        draftIdempotencyKey: nextKey,
        isSending: false,
      });
      return turn.draft;
    } catch (err) {
      set({ isSending: false });
      throw err;
    }
  },

  async uploadOcrFile(file: File) {
    set({ isUploadingOcr: true });
    try {
      const prevUrl = get().ocrImageUrl;
      if (prevUrl) URL.revokeObjectURL(prevUrl);

      const task = await ocrApi.upload(file);
      let finalTask = task;
      if (task.status !== "completed" && task.status !== "failed") {
        // Poll until completed in case worker runs asynchronously
        for (let i = 0; i < 30; i += 1) {
          await new Promise((r) => setTimeout(r, 1000));
          finalTask = await ocrApi.getTask(task.id);
          if (finalTask.status === "completed" || finalTask.status === "failed") break;
        }
      }

      let blobUrl: string | null = null;
      if ((finalTask.mime_type || "").startsWith("image/") || /\.(png|jpe?g|webp|bmp)$/i.test(finalTask.original_filename)) {
        try {
          blobUrl = await ocrApi.fetchImageBlobUrl(finalTask.id);
        } catch {
          blobUrl = finalTask.image_url || null;
        }
      }

      set({
        ocrTask: finalTask,
        ocrImageUrl: blobUrl,
        selectedItemLineNo: null,
        activeBbox: null,
        isUploadingOcr: false,
      });
      return finalTask;
    } catch (err) {
      set({ isUploadingOcr: false });
      throw err;
    }
  },

  async applyOcrToDraft(taskIdArg) {
    const targetId = taskIdArg || get().ocrTask?.id;
    if (!targetId) {
      throw new Error("请先上传并解析单据图片");
    }
    const draft = await ocrApi.applyToDraft(targetId);
    const firstBbox = draft.items?.[0]?.source_bbox || null;
    set({
      currentDraft: draft,
      draftIdempotencyKey: newIdempotencyKey(),
      selectedItemLineNo: draft.items?.[0]?.line_no ?? null,
      activeBbox: firstBbox,
    });
    return draft;
  },

  async patchCurrentDraft(patch: DraftUpdateRequest) {
    const draft = get().currentDraft;
    if (!draft) {
      throw new Error("当前没有可编辑的订单草稿");
    }
    set({ isPatchingDraft: true });
    try {
      const updated = await draftsApi.patch(draft.id, patch);
      set({ currentDraft: updated, isPatchingDraft: false });
      return updated;
    } catch (err) {
      set({ isPatchingDraft: false });
      throw err;
    }
  },

  async submitCurrentDraft(overQuotaReason) {
    const draft = get().currentDraft;
    if (!draft) {
      throw new Error("当前没有可提交的订单草稿");
    }
    const key = get().draftIdempotencyKey || newIdempotencyKey();
    set({ isSubmitting: true, draftIdempotencyKey: key });
    try {
      const submitted = await draftsApi.submit(draft.id, key, {
        over_quota_reason:
          overQuotaReason !== undefined ? overQuotaReason : draft.over_quota_reason,
      });
      set((state) => ({
        currentDraft: submitted,
        isSubmitting: false,
        ordersRefreshToken: state.ordersRefreshToken + 1,
        latestSubmittedOrderId: submitted.id,
      }));
      return submitted;
    } catch (err) {
      set({ isSubmitting: false });
      throw err;
    }
  },

  triggerOrdersRefresh(submittedOrderId) {
    set((state) => ({
      ordersRefreshToken: state.ordersRefreshToken + 1,
      latestSubmittedOrderId: submittedOrderId ?? state.latestSubmittedOrderId,
    }));
  },

  reset() {
    const prevUrl = get().ocrImageUrl;
    if (prevUrl) URL.revokeObjectURL(prevUrl);
    set({
      mode: "floating-closed",
      activeInputTab: "chat",
      activeSessionId: null,
      messages: [],
      chatInputText: "",
      ocrTask: null,
      ocrImageUrl: null,
      selectedItemLineNo: null,
      activeBbox: null,
      currentDraft: null,
      draftIdempotencyKey: null,
      isSending: false,
      isUploadingOcr: false,
      isPatchingDraft: false,
      isSubmitting: false,
      latestSubmittedOrderId: null,
      activeBatchTask: null,
    });
  },
}));
