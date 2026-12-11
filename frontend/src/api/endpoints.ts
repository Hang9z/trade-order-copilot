import { apiClient } from "./client";
import type {
  ApiResponse,
  AuditLog,
  BatchTaskResponse,
  ChatSession,
  ChatTurnResponse,
  Contract,
  DemoResetResponse,
  DraftUpdateRequest,
  LoginResponseData,
  Material,
  OcrTask,
  OrderDetail,
  OrderSummary,
  PaginatedData,
  SystemConfigItem,
  UserInfo,
} from "../types";

export const authApi = {
  async login(username: string, password: string): Promise<LoginResponseData> {
    const res = await apiClient.post<ApiResponse<LoginResponseData>>("/auth/login", {
      username,
      password,
    });
    return res.data.data;
  },
  async me(): Promise<UserInfo> {
    const res = await apiClient.get<ApiResponse<UserInfo>>("/auth/me");
    return res.data.data;
  },
};

export const ordersApi = {
  async list(params: {
    type?: string;
    status?: string;
    contract_no?: string;
    keyword?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedData<OrderSummary>> {
    const res = await apiClient.get<ApiResponse<PaginatedData<OrderSummary>>>("/orders", {
      params,
    });
    return res.data.data;
  },
  async getDetail(orderId: string): Promise<OrderDetail> {
    const res = await apiClient.get<ApiResponse<OrderDetail>>(`/orders/${orderId}`);
    return res.data.data;
  },
  async review(
    orderId: string,
    action: "approve" | "return_for_edit" | "reject",
    comment?: string
  ): Promise<OrderDetail> {
    const res = await apiClient.post<ApiResponse<OrderDetail>>(`/orders/${orderId}/review`, {
      action,
      comment: comment || null,
    });
    return res.data.data;
  },
};

export const contractsApi = {
  async list(params?: {
    contract_type?: string;
    status?: string;
    keyword?: string;
  }): Promise<Contract[]> {
    const res = await apiClient.get<ApiResponse<Contract[]>>("/contracts", { params });
    return res.data.data;
  },
};

export const materialsApi = {
  async list(keyword?: string): Promise<Material[]> {
    const res = await apiClient.get<ApiResponse<Material[]>>("/materials", {
      params: keyword ? { keyword } : undefined,
    });
    return res.data.data;
  },
};

export const chatApi = {
  async createSession(title = "新提单会话"): Promise<ChatSession> {
    const res = await apiClient.post<ApiResponse<ChatSession>>("/chat/sessions", { title });
    return res.data.data;
  },
  async getLatestSession(): Promise<ChatSession> {
    const res = await apiClient.get<ApiResponse<ChatSession>>("/chat/sessions/latest");
    return res.data.data;
  },
  async getSession(sessionId: string): Promise<ChatSession> {
    const res = await apiClient.get<ApiResponse<ChatSession>>(`/chat/sessions/${sessionId}`);
    return res.data.data;
  },
  async sendMessage(sessionId: string, content: string): Promise<ChatTurnResponse> {
    const res = await apiClient.post<ApiResponse<ChatTurnResponse>>(
      `/chat/sessions/${sessionId}/messages`,
      { content }
    );
    return res.data.data;
  },
};

export const ocrApi = {
  async upload(file: File): Promise<OcrTask> {
    const formData = new FormData();
    formData.append("file", file);
    const res = await apiClient.post<ApiResponse<OcrTask>>("/ocr/upload", formData);
    return res.data.data;
  },
  async getTask(taskId: string): Promise<OcrTask> {
    const res = await apiClient.get<ApiResponse<OcrTask>>(`/ocr/tasks/${taskId}`);
    return res.data.data;
  },
  async applyToDraft(taskId: string): Promise<OrderDetail> {
    const res = await apiClient.post<ApiResponse<OrderDetail>>(`/ocr/tasks/${taskId}/apply`);
    return res.data.data;
  },
  async fetchImageBlobUrl(taskId: string): Promise<string> {
    const res = await apiClient.get<Blob>(`/ocr/tasks/${taskId}/image`, {
      responseType: "blob",
    });
    return URL.createObjectURL(res.data);
  },
};

export const draftsApi = {
  async get(draftId: string): Promise<OrderDetail> {
    const res = await apiClient.get<ApiResponse<OrderDetail>>(`/drafts/${draftId}`);
    return res.data.data;
  },
  async patch(draftId: string, payload: DraftUpdateRequest): Promise<OrderDetail> {
    const res = await apiClient.patch<ApiResponse<OrderDetail>>(`/drafts/${draftId}`, payload);
    return res.data.data;
  },
  async submit(
    draftId: string,
    idempotencyKey: string,
    payload?: { over_quota_reason?: string | null; remark?: string | null }
  ): Promise<OrderDetail> {
    const res = await apiClient.post<ApiResponse<OrderDetail>>(
      `/drafts/${draftId}/submit`,
      payload || {},
      {
        headers: {
          "Idempotency-Key": idempotencyKey,
        },
      }
    );
    return res.data.data;
  },
};

export const batchApi = {
  async downloadTemplate(): Promise<Blob> {
    const res = await apiClient.get<Blob>("/batch/template", { responseType: "blob" });
    return res.data;
  },
  async upload(file: File): Promise<BatchTaskResponse> {
    const formData = new FormData();
    formData.append("file", file);
    const res = await apiClient.post<ApiResponse<BatchTaskResponse>>("/batch/upload", formData);
    return res.data.data;
  },
  async getTask(batchId: string): Promise<BatchTaskResponse> {
    const res = await apiClient.get<ApiResponse<BatchTaskResponse>>(`/batch/${batchId}`);
    return res.data.data;
  },
  async patchRow(
    batchId: string,
    rowId: number,
    payload: Record<string, unknown>
  ): Promise<BatchTaskResponse> {
    const res = await apiClient.patch<ApiResponse<BatchTaskResponse>>(
      `/batch/${batchId}/rows/${rowId}`,
      payload
    );
    return res.data.data;
  },
  async submit(batchId: string, rowIds?: number[]): Promise<BatchTaskResponse> {
    const res = await apiClient.post<ApiResponse<BatchTaskResponse>>(
      `/batch/${batchId}/submit`,
      rowIds ? { row_ids: rowIds } : {}
    );
    return res.data.data;
  },
};

export const adminApi = {
  async listContracts(params?: {
    dept_id?: string;
    contract_type?: string;
    status?: string;
    keyword?: string;
  }): Promise<Contract[]> {
    const res = await apiClient.get<ApiResponse<Contract[]>>("/admin/contracts", { params });
    return res.data.data;
  },
  async createContract(payload: Record<string, unknown>): Promise<Contract> {
    const res = await apiClient.post<ApiResponse<Contract>>("/admin/contracts", payload);
    return res.data.data;
  },
  async updateContract(contractId: string, payload: Record<string, unknown>): Promise<Contract> {
    const res = await apiClient.put<ApiResponse<Contract>>(
      `/admin/contracts/${contractId}`,
      payload
    );
    return res.data.data;
  },
  async deleteContract(contractId: string): Promise<void> {
    await apiClient.delete(`/admin/contracts/${contractId}`);
  },

  async listMaterials(keyword?: string): Promise<Material[]> {
    const res = await apiClient.get<ApiResponse<Material[]>>("/admin/materials", {
      params: keyword ? { keyword } : undefined,
    });
    return res.data.data;
  },
  async createMaterial(payload: Record<string, unknown>): Promise<Material> {
    const res = await apiClient.post<ApiResponse<Material>>("/admin/materials", payload);
    return res.data.data;
  },
  async updateMaterial(materialId: string, payload: Record<string, unknown>): Promise<Material> {
    const res = await apiClient.put<ApiResponse<Material>>(
      `/admin/materials/${materialId}`,
      payload
    );
    return res.data.data;
  },
  async deleteMaterial(materialId: string): Promise<void> {
    await apiClient.delete(`/admin/materials/${materialId}`);
  },

  async getConfigs(): Promise<SystemConfigItem[]> {
    const res = await apiClient.get<ApiResponse<SystemConfigItem[]>>("/admin/configs");
    return res.data.data;
  },
  async updateConfigs(
    items: Array<{
      config_key: string;
      config_value: Record<string, unknown>;
      category?: string;
      description?: string;
    }>
  ): Promise<SystemConfigItem[]> {
    const res = await apiClient.put<ApiResponse<SystemConfigItem[]>>("/admin/configs", { items });
    return res.data.data;
  },

  async listAuditLogs(params: {
    operator?: string;
    action?: string;
    over_quota_flag?: boolean;
    order_no?: string;
    start_time?: string;
    end_time?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedData<AuditLog>> {
    const res = await apiClient.get<ApiResponse<PaginatedData<AuditLog>>>("/admin/audit-logs", {
      params,
    });
    return res.data.data;
  },

  async resetDemoData(): Promise<DemoResetResponse> {
    const res = await apiClient.post<ApiResponse<DemoResetResponse>>("/admin/demo/reset");
    return res.data.data;
  },

  async downloadDemoAsset(assetName: string): Promise<Blob> {
    const res = await apiClient.get<Blob>(`/admin/demo/assets/${assetName}`, {
      responseType: "blob",
    });
    return res.data;
  },
};
