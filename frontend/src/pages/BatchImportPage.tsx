import {
  CheckCircleOutlined,
  DownloadOutlined,
  ExclamationCircleOutlined,
  InboxOutlined,
  SendOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  Input,
  InputNumber,
  Progress,
  Space,
  Table,
  Tag,
  Upload,
} from "antd";
import { useEffect, useState } from "react";
import { extractApiErrorMessage } from "../api/client";
import { batchApi } from "../api/endpoints";
import { OrderDrawer } from "../components/OrderDrawer";
import { OrderTypeTag, formatCurrency } from "../components/StatusBadges";
import { useAssistantStore } from "../stores/useAssistantStore";
import type { BatchRowResult } from "../types";
import { notify as message } from "../utils/notify";

export function BatchImportPage() {
  const {
    activeBatchTask: batch,
    setActiveBatchTask: setBatch,
    triggerOrdersRefresh,
  } = useAssistantStore();

  const [uploading, setUploading] = useState(false);
  const [uploadPercent, setUploadPercent] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [selectedRowIds, setSelectedRowIds] = useState<number[]>([]);
  const [drawerOrderId, setDrawerOrderId] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);

  useEffect(() => {
    if (batch) {
      setSelectedRowIds(batch.rows.filter((r) => r.can_submit).map((r) => r.row_id));
    } else {
      setSelectedRowIds([]);
    }
  }, [batch?.batch_id, batch?.updated_at]);

  const handleDownloadTemplate = async () => {
    try {
      const blob = await batchApi.downloadTemplate();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "智能商贸批量提单模板.xlsx";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      message.error(extractApiErrorMessage(err, "下载模板失败"));
    }
  };

  const handleRowPatch = async (rowId: number, patch: Record<string, unknown>) => {
    if (!batch) return;
    try {
      const updated = await batchApi.patchRow(batch.batch_id, rowId, patch);
      setBatch(updated);
      setSelectedRowIds(updated.rows.filter((r) => r.can_submit).map((r) => r.row_id));
      message.success(`第 ${rowId} 行已重新校验`);
    } catch (err) {
      message.error(extractApiErrorMessage(err, "更新行数据失败"));
    }
  };

  const handleSubmit = async () => {
    if (!batch) return;
    setSubmitting(true);
    try {
      const res = await batchApi.submit(batch.batch_id, selectedRowIds);
      setBatch(res);
      setSelectedRowIds(res.rows.filter((r) => r.can_submit).map((r) => r.row_id));
      triggerOrdersRefresh();
      message.success(`批量并发提交完成，已成功生成 ${res.summary.submitted_rows} 笔正式订单`);
    } catch (err) {
      message.error(extractApiErrorMessage(err, "批量提交失败"));
    } finally {
      setSubmitting(false);
    }
  };

  const submittedOrders = (batch?.rows || []).filter((r) => r.submitted_order_no && r.submitted_order_id);
  const anomalyCount = (batch?.summary.error_rows || 0) + (batch?.summary.warning_rows || 0);

  return (
    <div className="mx-auto max-w-[1520px] space-y-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="m-0 text-xl font-semibold text-slate-900">Excel 批量导入与数据中心</h1>
          <p className="m-0 mt-0.5 text-xs text-slate-500">
            支持标准模板下载、逐行合同与额度风控校验、行内直接修复即时重验及并发批量提单
          </p>
        </div>
        <Space>
          <Button icon={<DownloadOutlined />} onClick={handleDownloadTemplate}>
            下载标准 Excel 模板
          </Button>
          {batch && (
            <Button
              type="primary"
              icon={<SendOutlined />}
              loading={submitting}
              disabled={selectedRowIds.length === 0}
              onClick={handleSubmit}
            >
              批量提交所选有效行 ({selectedRowIds.length})
            </Button>
          )}
        </Space>
      </div>

      {/* Summary KPI cards */}
      {batch && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Card size="small" className="shadow-sm">
            <div className="text-xs text-slate-500">总行数</div>
            <div className="mt-1 text-xl font-semibold text-slate-900">
              {batch.summary.total_rows} 行
            </div>
            <div className="mt-0.5 truncate text-[11px] text-slate-400">
              文件：{batch.original_filename}
            </div>
          </Card>
          <Card size="small" className="shadow-sm">
            <div className="text-xs text-slate-500">校验通过（待提交）</div>
            <div className="mt-1 text-xl font-semibold text-emerald-600">
              {batch.summary.valid_rows} 行
            </div>
            <div className="mt-0.5 text-[11px] text-slate-400">要素齐全且额度充足</div>
          </Card>
          <Card
            size="small"
            className={`shadow-sm ${batch.summary.error_rows > 0 ? "border-red-300 bg-red-50/40" : ""}`}
          >
            <div className="text-xs text-slate-500">异常 / 预警行数</div>
            <div
              className={`mt-1 text-xl font-semibold ${
                batch.summary.error_rows > 0 ? "text-red-600" : "text-amber-600"
              }`}
            >
              {anomalyCount} 行（拦截 {batch.summary.error_rows} / 预警 {batch.summary.warning_rows}）
            </div>
            <div className="mt-0.5 text-[11px] text-slate-400">支持行内直接修改重验</div>
          </Card>
          <Card size="small" className="shadow-sm">
            <div className="text-xs text-slate-500">已提交正式订单</div>
            <div className="mt-1 text-xl font-semibold text-blue-600">
              {batch.summary.submitted_rows} 笔
            </div>
            <div className="mt-0.5 text-[11px] text-slate-400">点击单号可查看详情抽屉</div>
          </Card>
        </div>
      )}

      {/* Upload Area */}
      <Card size="small" className="shadow-sm">
        <Upload.Dragger
          accept=".xlsx"
          multiple={false}
          showUploadList={false}
          disabled={uploading}
          customRequest={async (opts) => {
            setUploading(true);
            setUploadPercent(35);
            const timer = window.setInterval(() => {
              setUploadPercent((p) => (p < 85 ? p + 15 : p));
            }, 180);
            try {
              const res = await batchApi.upload(opts.file as File);
              setUploadPercent(100);
              setBatch(res);
              message.success(`已解析 ${res.summary.total_rows} 行数据，请核对校验结果`);
              opts.onSuccess?.({});
            } catch (err) {
              const msg = extractApiErrorMessage(err, "Excel 解析失败");
              message.error(msg);
              opts.onError?.(new Error(msg));
            } finally {
              window.clearInterval(timer);
              setUploading(false);
            }
          }}
        >
          <p className="ant-upload-drag-icon">
            <InboxOutlined className="text-blue-500" />
          </p>
          <p className="ant-upload-text text-sm font-medium">
            点击或拖拽上传 `.xlsx` 批量提单文件（支持 `demo_batch_orders.xlsx`）
          </p>
          <p className="ant-upload-hint text-xs text-slate-400">
            自动校验合同归属、部门权限、物料标准编码、单价完整性与合同履约额度
          </p>
        </Upload.Dragger>

        {uploading && (
          <div className="mt-3">
            <Progress percent={uploadPercent} status="active" size="small" />
          </div>
        )}
      </Card>

      {/* Submitted Order Links Banner */}
      {submittedOrders.length > 0 && (
        <Alert
          type="success"
          showIcon
          icon={<CheckCircleOutlined />}
          message={`本次批量已成功生成 ${submittedOrders.length} 笔正式订单`}
          description={
            <div className="mt-1.5 flex flex-wrap gap-2">
              {submittedOrders.map((r) => (
                <Button
                  key={r.row_id}
                  size="small"
                  type="link"
                  className="h-auto rounded border border-blue-200 bg-blue-50 px-2 py-0.5 font-mono text-xs"
                  onClick={() => {
                    if (r.submitted_order_id) {
                      setDrawerOrderId(r.submitted_order_id);
                      setDrawerOpen(true);
                    }
                  }}
                >
                  第{r.row_number}行：{r.submitted_order_no}
                  {r.order_status === "pending_special_approval" ? "（待特批）" : "（待审批）"}
                </Button>
              ))}
            </div>
          }
        />
      )}

      {/* Multi-row Validation Table */}
      {batch && (
        <Card
          size="small"
          className="shadow-sm"
          title={
            <Space>
              <span>批量解析与行内修复明细表</span>
              <Tag color="blue">{batch.original_filename}</Tag>
            </Space>
          }
          extra={
            <span className="text-xs text-slate-400">
              文件 SHA-256：{batch.file_sha256.slice(0, 16)}...
            </span>
          }
        >
          {batch.summary.error_rows > 0 && (
            <Alert
              type="error"
              showIcon
              icon={<ExclamationCircleOutlined />}
              className="mb-3"
              message={`检测到 ${batch.summary.error_rows} 条异常拦截行，可直接修改下方合同编号、单价或补充超额说明，失焦后自动重新校验。`}
            />
          )}

          <Table<BatchRowResult>
            rowKey="row_id"
            size="small"
            pagination={false}
            scroll={{ x: 1480 }}
            dataSource={batch.rows}
            rowClassName={(row) => (row.status === "error" ? "batch-row-error" : "")}
            rowSelection={{
              selectedRowKeys: selectedRowIds,
              getCheckboxProps: (row) => ({ disabled: !row.can_submit }),
              onChange: (keys) => setSelectedRowIds(keys.map(Number)),
            }}
            columns={[
              { title: "行号", dataIndex: "row_number", width: 64, align: "center" },
              {
                title: "类型",
                dataIndex: "order_type",
                width: 92,
                render: (v: string | null) =>
                  v ? <OrderTypeTag orderType={v} /> : <Tag>-</Tag>,
              },
              {
                title: "合同编号",
                width: 145,
                render: (_, row) => {
                  const hasContractErr = row.errors.some((e) => e.includes("合同"));
                  return (
                    <Input
                      key={`c-${row.row_id}-${row.contract_no ?? ""}`}
                      size="small"
                      disabled={row.status === "submitted"}
                      status={hasContractErr ? "error" : undefined}
                      defaultValue={row.contract_no || ""}
                      onPressEnter={(e) => e.currentTarget.blur()}
                      onBlur={(e) => {
                        const val = e.target.value.trim();
                        if (val !== (row.contract_no || "")) {
                          handleRowPatch(row.row_id, { contract_no: val });
                        }
                      }}
                    />
                  );
                },
              },
              {
                title: "工程项目",
                dataIndex: "project_name",
                width: 145,
                ellipsis: true,
                render: (v: string | null) => v || <span className="text-slate-400">-</span>,
              },
              {
                title: "物资原词 / 标准编码",
                width: 215,
                render: (_, row) => (
                  <div className="space-y-1 text-xs">
                    <Input
                      key={`m-${row.row_id}-${row.raw_material_text ?? ""}`}
                      size="small"
                      disabled={row.status === "submitted"}
                      defaultValue={row.raw_material_text || ""}
                      onPressEnter={(e) => e.currentTarget.blur()}
                      onBlur={(e) => {
                        const val = e.target.value.trim();
                        if (val !== (row.raw_material_text || "")) {
                          handleRowPatch(row.row_id, { raw_material_text: val });
                        }
                      }}
                    />
                    <div className="flex flex-wrap items-center gap-1">
                      {row.std_code ? (
                        <Tag color="cyan" className="mr-0 text-[11px]">
                          {row.std_code} · {row.std_name}
                        </Tag>
                      ) : (
                        <Tag color="error" className="mr-0 text-[11px]">
                          未匹配标准编码
                        </Tag>
                      )}
                    </div>
                  </div>
                ),
              },
              {
                title: "数量",
                width: 110,
                render: (_, row) => (
                  <div className="flex items-center gap-1">
                    <InputNumber
                      key={`q-${row.row_id}-${row.quantity ?? ""}`}
                      size="small"
                      min={0.01}
                      disabled={row.status === "submitted"}
                      defaultValue={row.quantity ? Number(row.quantity) : undefined}
                      onBlur={(e) => {
                        const num = Number(e.target.value);
                        if (!Number.isNaN(num) && num > 0 && num !== Number(row.quantity || 0)) {
                          handleRowPatch(row.row_id, { quantity: num });
                        }
                      }}
                      style={{ width: 76 }}
                    />
                    <span className="text-xs text-slate-500">{row.unit || "吨"}</span>
                  </div>
                ),
              },
              {
                title: "含税单价(元)",
                width: 115,
                render: (_, row) => {
                  const hasPriceErr = row.errors.some((e) => e.includes("单价"));
                  return (
                    <InputNumber
                      key={`p-${row.row_id}-${row.tax_price ?? ""}`}
                      size="small"
                      min={0.01}
                      disabled={row.status === "submitted"}
                      status={hasPriceErr ? "error" : undefined}
                      placeholder="必填"
                      defaultValue={row.tax_price ? Number(row.tax_price) : undefined}
                      onBlur={(e) => {
                        const num = Number(e.target.value);
                        if (!Number.isNaN(num) && num > 0 && num !== Number(row.tax_price || 0)) {
                          handleRowPatch(row.row_id, { tax_price: num });
                        }
                      }}
                      style={{ width: 100 }}
                    />
                  );
                },
              },
              {
                title: "总金额",
                dataIndex: "line_amount",
                width: 115,
                align: "right",
                render: (v: string) => <span className="font-semibold">{formatCurrency(v)}</span>,
              },
              {
                title: "超额说明",
                width: 175,
                render: (_, row) => {
                  const needReason = row.is_over_quota && !row.over_quota_reason;
                  return (
                    <Input
                      key={`r-${row.row_id}-${row.over_quota_reason ?? ""}`}
                      size="small"
                      placeholder={row.is_over_quota ? "超额必填说明" : "可选"}
                      status={needReason ? "error" : undefined}
                      disabled={row.status === "submitted"}
                      defaultValue={row.over_quota_reason || ""}
                      onPressEnter={(e) => e.currentTarget.blur()}
                      onBlur={(e) => {
                        const val = e.target.value.trim();
                        if (val !== (row.over_quota_reason || "")) {
                          handleRowPatch(row.row_id, { over_quota_reason: val });
                        }
                      }}
                    />
                  );
                },
              },
              {
                title: "校验状态",
                dataIndex: "status",
                width: 105,
                render: (s: string) => {
                  const map: Record<string, { color: string; text: string }> = {
                    valid: { color: "success", text: "待提交" },
                    warning: { color: "warning", text: "超额待特批" },
                    error: { color: "error", text: "异常拦截" },
                    submitted: { color: "blue", text: "已提交" },
                  };
                  const m = map[s] || { color: "default", text: s };
                  return <Tag color={m.color}>{m.text}</Tag>;
                },
              },
              {
                title: "异常原因 / 正式单号",
                width: 245,
                render: (_, row) => (
                  <div className="space-y-1 text-xs">
                    {row.submitted_order_no && row.submitted_order_id && (
                      <Button
                        type="link"
                        size="small"
                        className="h-auto p-0 font-mono text-xs"
                        onClick={() => {
                          setDrawerOrderId(row.submitted_order_id!);
                          setDrawerOpen(true);
                        }}
                      >
                        {row.submitted_order_no}
                      </Button>
                    )}
                    {row.errors.map((e, i) => (
                      <div key={i} className="font-medium text-red-600">
                        {e}
                      </div>
                    ))}
                    {row.warnings.map((w, i) => (
                      <div key={i} className="text-amber-600">
                        {w}
                      </div>
                    ))}
                  </div>
                ),
              },
            ]}
          />
        </Card>
      )}

      <OrderDrawer
        orderId={drawerOrderId}
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
      />
    </div>
  );
}
