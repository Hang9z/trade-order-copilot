import { InboxOutlined, CheckCircleOutlined, FileSearchOutlined } from "@ant-design/icons";
import { Alert, Button, Spin, Tag, Upload } from "antd";
import type { UploadProps } from "antd";
import { extractApiErrorMessage } from "../api/client";
import { useAssistantStore } from "../stores/useAssistantStore";
import { notify as message } from "../utils/notify";
import { formatCurrency } from "./StatusBadges";

export function OcrBboxViewer() {
  const {
    ocrTask,
    ocrImageUrl,
    activeBbox,
    selectedItemLineNo,
    isUploadingOcr,
    uploadOcrFile,
    applyOcrToDraft,
    currentDraft,
  } = useAssistantStore();

  const uploadProps: UploadProps = {
    multiple: false,
    showUploadList: false,
    accept: ".png,.jpg,.jpeg,.webp,.bmp,.pdf",
    customRequest: async (options) => {
      try {
        const file = options.file as File;
        await uploadOcrFile(file);
        message.success(`单据「${file.name}」三级解析完成`);
        options.onSuccess?.({});
      } catch (err) {
        const msg = extractApiErrorMessage(err, "单据上传解析失败");
        message.error(msg);
        options.onError?.(new Error(msg));
      }
    },
  };

  const handleApply = async () => {
    try {
      await applyOcrToDraft();
      message.success("已将单据识别结果应用至右侧订单草稿");
    } catch (err) {
      message.error(extractApiErrorMessage(err, "应用草稿失败"));
    }
  };

  const blocks = ocrTask?.blocks || [];
  const extracted = ocrTask?.extracted_result;
  const highlightedBbox = activeBbox?.bbox;

  const isSameBbox = (a: number[], b?: number[] | null) => {
    if (!b || a.length < 4 || b.length < 4) return false;
    return a.every((v, idx) => Math.abs(v - b[idx]) < 0.005);
  };

  return (
    <div className="flex h-full flex-col gap-3 overflow-y-auto pr-1">
      <Upload.Dragger {...uploadProps} disabled={isUploadingOcr} className="bg-slate-50">
        <p className="ant-upload-drag-icon">
          <InboxOutlined className="text-blue-500" />
        </p>
        <p className="ant-upload-text text-sm font-medium text-slate-700">
          点击或拖拽上传发货单 / 签收单 / PDF
        </p>
        <p className="ant-upload-hint text-xs text-slate-400">
          支持 MinerU 版面还原 + LLM 抽取纠错 + VLM 异常复核三级流水线
        </p>
      </Upload.Dragger>

      {isUploadingOcr && (
        <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-blue-100 bg-blue-50/50 py-6 text-xs text-blue-600">
          <Spin />
          <span>正在执行 MinerU + LLM + VLM 三级解析...</span>
        </div>
      )}

      {ocrTask && !isUploadingOcr && (
        <>
          <div className="rounded-lg border border-slate-200 bg-white p-3 space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <FileSearchOutlined className="text-blue-600" />
                <span className="text-xs font-semibold text-slate-800">
                  {ocrTask.original_filename}
                </span>
                <Tag color={ocrTask.status === "completed" ? "success" : "processing"}>
                  {ocrTask.status === "completed" ? "解析完成" : ocrTask.status}
                </Tag>
                {ocrTask.vlm_fallback_used && <Tag color="purple">已触发 VLM 复核</Tag>}
              </div>
              <Button
                type="primary"
                size="small"
                icon={<CheckCircleOutlined />}
                disabled={ocrTask.status !== "completed"}
                onClick={handleApply}
              >
                {currentDraft && ocrTask.target_order_id === currentDraft.id ? "已应用至草稿" : "一键应用至订单"}
              </Button>
            </div>

            <div className="font-mono text-[11px] text-slate-400 truncate">
              SHA-256: {ocrTask.file_sha256}
            </div>

            {extracted && (
              <div className="grid grid-cols-2 gap-1.5 rounded bg-slate-50 p-2 text-xs text-slate-700">
                <div>合同号：{extracted.contract_no || "-"}</div>
                <div>总额：{formatCurrency(extracted.total_amount)}</div>
                <div>项目：{extracted.project_name || "-"}</div>
                <div>交期：{extracted.delivery_date || "-"}</div>
              </div>
            )}

            {extracted?.is_over_quota && (
              <Alert
                type="warning"
                showIcon
                message={`识别金额超出合同剩余额度 ${formatCurrency(extracted.over_quota_amount)}`}
                className="py-1.5 text-xs"
              />
            )}
          </div>

          {ocrImageUrl && (
            <div className="rounded-lg border border-slate-200 bg-slate-900/5 p-2">
              <div className="mb-1.5 flex items-center justify-between text-xs text-slate-500">
                <span>单据原图坐标定位（点击右侧物资行可高亮对应区域）</span>
                {selectedItemLineNo && (
                  <Tag color="red" className="mr-0">
                    已定位第 {selectedItemLineNo} 行
                  </Tag>
                )}
              </div>
              <div className="relative w-full overflow-hidden rounded border border-slate-200 bg-white">
                <img
                  src={ocrImageUrl}
                  alt={ocrTask.original_filename}
                  className="block h-auto w-full select-none"
                />
                <svg
                  viewBox="0 0 1000 1000"
                  preserveAspectRatio="none"
                  className="pointer-events-none absolute inset-0 h-full w-full"
                >
                  {blocks.map((blk, idx) => {
                    const [x1, y1, x2, y2] = blk.bbox;
                    const active = isSameBbox(blk.bbox, highlightedBbox);
                    return (
                      <g key={`${blk.field_hint || blk.block_type}-${idx}`}>
                        <rect
                          x={x1 * 1000}
                          y={y1 * 1000}
                          width={Math.max(4, (x2 - x1) * 1000)}
                          height={Math.max(4, (y2 - y1) * 1000)}
                          fill={active ? "rgba(239, 68, 68, 0.20)" : "rgba(22, 93, 255, 0.08)"}
                          stroke={active ? "#ef4444" : "#165dff"}
                          strokeWidth={active ? 4 : 1.8}
                          rx={4}
                        />
                      </g>
                    );
                  })}
                </svg>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
