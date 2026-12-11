import {
  CloseOutlined,
  ExpandOutlined,
  FileImageOutlined,
  RobotOutlined,
  SendOutlined,
} from "@ant-design/icons";
import { Alert, Badge, Button, Input, Tag, Upload } from "antd";
import { useNavigate } from "react-router-dom";
import { extractApiErrorMessage } from "../api/client";
import { useAssistantStore } from "../stores/useAssistantStore";
import { notify as message } from "../utils/notify";
import { OrderStatusTag, formatCurrency } from "./StatusBadges";

export function FloatingWidget() {
  const navigate = useNavigate();
  const {
    mode,
    setMode,
    messages,
    chatInputText,
    setChatInputText,
    currentDraft,
    isSending,
    isUploadingOcr,
    isPatchingDraft,
    isSubmitting,
    sendChatMessage,
    uploadOcrFile,
    applyOcrToDraft,
    patchCurrentDraft,
    submitCurrentDraft,
  } = useAssistantStore();

  if (mode === "fullscreen") return null;

  const hasUnsavedDraft = Boolean(currentDraft && !currentDraft.order_no);

  const handleOpenFullscreen = () => {
    setMode("fullscreen");
    navigate("/workbench");
  };

  const handleSend = async () => {
    if (!chatInputText.trim()) return;
    try {
      await sendChatMessage();
    } catch (err) {
      message.error(extractApiErrorMessage(err, "对话发送失败"));
    }
  };

  const handleQuickSubmit = async () => {
    try {
      const submitted = await submitCurrentDraft();
      message.success(`提交成功！正式单号：${submitted.order_no}`);
    } catch (err) {
      message.error(extractApiErrorMessage(err, "提单失败"));
    }
  };

  if (mode === "floating-closed") {
    return (
      <div className="fixed bottom-6 right-6 z-50">
        <Badge dot={hasUnsavedDraft} offset={[-4, 4]}>
          <Button
            type="primary"
            size="large"
            shape="round"
            icon={<RobotOutlined />}
            className="h-12 px-5 shadow-lg"
            onClick={() => setMode("floating-open")}
          >
            智能提单助手
          </Button>
        </Badge>
      </div>
    );
  }

  return (
    <div
      data-testid="floating-assistant-panel"
      className="fixed bottom-6 right-6 z-50 flex h-[620px] w-[420px] flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xl"
    >
      {/* Header */}
      <div className="flex items-center justify-between bg-gradient-to-r from-blue-600 to-blue-700 px-4 py-3 text-white">
        <div className="flex items-center gap-2">
          <RobotOutlined className="text-lg" />
          <span className="font-semibold">智能提单助手</span>
          {hasUnsavedDraft && <Tag color="gold">草稿待提交</Tag>}
        </div>
        <div className="flex items-center gap-1">
          <Button
            type="text"
            size="small"
            icon={<ExpandOutlined />}
            className="text-white hover:bg-white/15 hover:text-white"
            onClick={handleOpenFullscreen}
          >
            进入全屏工作台
          </Button>
          <Button
            type="text"
            size="small"
            icon={<CloseOutlined />}
            aria-label="收起悬浮窗"
            className="text-white hover:bg-white/15 hover:text-white"
            onClick={() => setMode("floating-closed")}
          />
        </div>
      </div>

      {/* Messages area */}
      <div className="flex-1 space-y-2.5 overflow-y-auto bg-slate-50 p-3">
        {messages.length === 0 ? (
          <div className="rounded-lg border border-slate-200 bg-white p-3 text-xs leading-relaxed text-slate-600">
            <div className="mb-1.5 font-semibold text-slate-800">支持一句话或单据图片极速提单</div>
            <div>示例：“给中建八局科技城项目下 200 吨 HRB400E 螺纹钢，走 2026-WZ-089 合同，后天送到一号工地”</div>
          </div>
        ) : (
          messages.map((m) => (
            <div
              key={m.id}
              className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-[88%] whitespace-pre-wrap rounded-lg px-3 py-2 text-xs leading-relaxed ${
                  m.role === "user"
                    ? "bg-blue-600 text-white"
                    : "border border-slate-200 bg-white text-slate-700"
                }`}
              >
                {m.content}
              </div>
            </div>
          ))
        )}

        {/* Compact Draft Preview Card */}
        {currentDraft && (
          <div className="rounded-lg border border-blue-200 bg-white p-3 shadow-sm space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-800">
                {currentDraft.order_no ? `正式单号：${currentDraft.order_no}` : "当前提单草稿"}
              </span>
              <OrderStatusTag status={currentDraft.status} />
            </div>
            <div className="text-xs text-slate-600 space-y-0.5">
              <div>合同：{currentDraft.contract_no || "待补充"} ｜ 总额：{formatCurrency(currentDraft.total_amount)}</div>
              <div>
                明细：
                {currentDraft.items.length > 0
                  ? currentDraft.items
                      .map((it) => `${it.std_name || it.raw_material_text} ${Number(it.quantity)}${it.unit}`)
                      .join("；")
                  : "暂无明细"}
              </div>
            </div>

            {currentDraft.is_over_quota && (
              <Alert
                type="error"
                showIcon
                message={`超出合同剩余额度 ${formatCurrency(currentDraft.over_quota_amount)}`}
                className="py-1 text-xs"
              />
            )}

            {currentDraft.is_over_quota && !currentDraft.order_no && (
              <Input
                size="small"
                placeholder="超额特批说明（必填，如：项目追加采购）"
                defaultValue={currentDraft.over_quota_reason || ""}
                onBlur={(e) => {
                  const val = e.target.value.trim();
                  if (val !== (currentDraft.over_quota_reason || "")) {
                    patchCurrentDraft({ over_quota_reason: val }).catch(() => undefined);
                  }
                }}
              />
            )}

            {!currentDraft.order_no && (
              <div className="flex items-center justify-end gap-2 pt-1">
                <Button size="small" onClick={handleOpenFullscreen}>
                  编辑详情
                </Button>
                <Button
                  type="primary"
                  size="small"
                  loading={isSubmitting || isPatchingDraft}
                  onClick={handleQuickSubmit}
                >
                  一键提单
                </Button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Input footer */}
      <div className="border-t border-slate-200 bg-white p-3 space-y-2">
        <div className="flex items-center gap-2">
          <Upload
            showUploadList={false}
            accept=".png,.jpg,.jpeg,.webp,.bmp,.pdf"
            customRequest={async (opts) => {
              try {
                await uploadOcrFile(opts.file as File);
                await applyOcrToDraft();
                message.success("单据已识别并填入草稿");
                opts.onSuccess?.({});
              } catch (err) {
                const msg = extractApiErrorMessage(err, "单据识别失败");
                message.error(msg);
                opts.onError?.(new Error(msg));
              }
            }}
          >
            <Button size="small" icon={<FileImageOutlined />} loading={isUploadingOcr}>
              上传单据图
            </Button>
          </Upload>
          <span className="text-[11px] text-slate-400">支持文本对话与单据图同步草稿</span>
        </div>

        <div className="flex gap-2">
          <Input
            placeholder="输入提单指令，按回车发送..."
            value={chatInputText}
            onChange={(e) => setChatInputText(e.target.value)}
            onPressEnter={handleSend}
            disabled={isSending}
          />
          <Button
            type="primary"
            icon={<SendOutlined />}
            loading={isSending}
            onClick={handleSend}
          >
            发送
          </Button>
        </div>
      </div>
    </div>
  );
}
