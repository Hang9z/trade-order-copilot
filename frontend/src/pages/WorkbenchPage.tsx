import {
  CheckCircleOutlined,
  CompressOutlined,
  FileExcelOutlined,
  FileImageOutlined,
  FileTextOutlined,
  HistoryOutlined,
  MessageOutlined,
  PlusCircleOutlined,
  QuestionCircleOutlined,
  SaveOutlined,
  SendOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  DatePicker,
  Empty,
  Input,
  InputNumber,
  Segmented,
  Select,
  Space,
  Table,
  Tag,
  Tooltip,
  Upload,
} from "antd";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { extractApiErrorMessage } from "../api/client";
import { batchApi, contractsApi } from "../api/endpoints";
import { notify as message } from "../utils/notify";
import { OcrBboxViewer } from "../components/OcrBboxViewer";
import { OrderDrawer } from "../components/OrderDrawer";
import { QuotaCards } from "../components/QuotaCards";
import { OrderStatusTag, formatCurrency } from "../components/StatusBadges";
import { type InputTab, useAssistantStore } from "../stores/useAssistantStore";
import { useAuthStore } from "../stores/useAuthStore";
import type { Contract, OrderItem } from "../types";

const DEMO_NL_PROMPT =
  "给中建八局科技城项目下 200 吨 HRB400E 螺纹钢，走 2026-WZ-089 合同，后天送到一号工地";

export function WorkbenchPage() {
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const {
    activeInputTab,
    setActiveInputTab,
    setMode,
    messages,
    chatInputText,
    setChatInputText,
    currentDraft,
    selectedItemLineNo,
    setSelectedItemLineNo,
    isSending,
    isPatchingDraft,
    isSubmitting,
    startNewSession,
    loadLatestSession,
    sendChatMessage,
    patchCurrentDraft,
    submitCurrentDraft,
    activeBatchTask,
    setActiveBatchTask,
  } = useAssistantStore();

  const [contracts, setContracts] = useState<Contract[]>([]);
  const [addressInput, setAddressInput] = useState("");
  const [reasonInput, setReasonInput] = useState("");
  const [uploadingBatch, setUploadingBatch] = useState(false);
  const [detailDrawerOpen, setDetailDrawerOpen] = useState(false);
  const [helpVisible, setHelpVisible] = useState(false);

  useEffect(() => {
    contractsApi
      .list()
      .then(setContracts)
      .catch(() => undefined);
  }, [currentDraft?.order_no]);

  useEffect(() => {
    setAddressInput(currentDraft?.delivery_address || "");
    setReasonInput(currentDraft?.over_quota_reason || "");
  }, [currentDraft?.id, currentDraft?.delivery_address, currentDraft?.over_quota_reason]);

  const isLockedSubmitted = Boolean(currentDraft?.order_no);

  const handleSendChat = async () => {
    if (!chatInputText.trim()) return;
    try {
      await sendChatMessage();
    } catch (err) {
      message.error(extractApiErrorMessage(err, "发送指令失败"));
    }
  };

  const handleItemPatch = async (
    lineNo: number,
    changes: { quantity?: number | null; tax_price?: number | null }
  ) => {
    if (!currentDraft || isLockedSubmitted) return;
    const items = currentDraft.items.map((it) => ({
      std_code: it.std_code,
      raw_material_text: it.raw_material_text,
      quantity:
        it.line_no === lineNo && changes.quantity !== undefined
          ? changes.quantity
          : Number(it.quantity),
      unit: it.unit,
      tax_price:
        it.line_no === lineNo && changes.tax_price !== undefined
          ? changes.tax_price
          : it.tax_price !== null && it.tax_price !== undefined
          ? Number(it.tax_price)
          : null,
      source_bbox: it.source_bbox || null,
    }));
    try {
      await patchCurrentDraft({ items });
    } catch (err) {
      message.error(extractApiErrorMessage(err, "更新明细失败"));
    }
  };

  const handleSaveDraft = async () => {
    if (!currentDraft || isLockedSubmitted) return;
    try {
      await patchCurrentDraft({
        delivery_address: addressInput,
        over_quota_reason: reasonInput.trim() || null,
      });
      message.success("草稿已暂存并完成风控重算");
    } catch (err) {
      message.error(extractApiErrorMessage(err, "暂存草稿失败"));
    }
  };

  const handleSubmitOrder = async () => {
    if (!currentDraft || isLockedSubmitted) return;
    try {
      if (addressInput !== (currentDraft.delivery_address || "")) {
        await patchCurrentDraft({ delivery_address: addressInput });
      }
      const submitted = await submitCurrentDraft(reasonInput.trim() || null);
      message.success(
        submitted.status === "pending_special_approval"
          ? `超额特批单提交成功！正式单号：${submitted.order_no}`
          : `提单成功！正式单号：${submitted.order_no}`
      );
    } catch (err) {
      message.error(extractApiErrorMessage(err, "提交订单失败"));
    }
  };

  const hasWarningCode = (code: string) =>
    currentDraft?.field_warnings.some((w) => w.code === code) ?? false;
  const isMissingField = (field: string) =>
    currentDraft?.missing_fields.includes(field) ?? false;

  return (
    <div className="mx-auto flex h-[calc(100vh-56px)] max-w-[1600px] flex-col gap-3 p-4 lg:flex-row">
      {/* Left 42%: Multimodal Input Pane */}
      <div className="flex h-full w-full flex-col rounded-xl border border-slate-200 bg-white shadow-sm lg:w-[42%]">
        <div className="border-b border-slate-200 px-4 py-3">
          <Segmented
            block
            value={activeInputTab}
            onChange={(val) => setActiveInputTab(val as InputTab)}
            options={[
              { label: "文本对话", value: "chat", icon: <MessageOutlined /> },
              { label: "单据图片 OCR", value: "ocr", icon: <FileImageOutlined /> },
              { label: "Excel 批量解析", value: "excel", icon: <FileExcelOutlined /> },
            ]}
          />
        </div>

        <div className="flex flex-1 flex-col overflow-hidden p-4">
          {activeInputTab === "chat" && (
            <div className="flex h-full flex-col gap-3">
              {/* Quick 4 action chips */}
              <div className="flex flex-wrap items-center gap-2">
                <Button
                  size="small"
                  icon={<PlusCircleOutlined />}
                  onClick={() =>
                    startNewSession(
                      "新建销售订单",
                      "请帮我按销售合同下发一笔订单："
                    )
                  }
                >
                  新建销售订单
                </Button>
                <Button
                  size="small"
                  icon={<PlusCircleOutlined />}
                  onClick={() =>
                    startNewSession(
                      "新建采购订单",
                      "请帮我按采购合同下发一笔订单："
                    )
                  }
                >
                  新建采购订单
                </Button>
                <Button
                  size="small"
                  icon={<HistoryOutlined />}
                  onClick={() =>
                    loadLatestSession()
                      .then(() => message.success("已恢复最近一次会话与草稿"))
                      .catch((e) => message.error(extractApiErrorMessage(e)))
                  }
                >
                  继续上次
                </Button>
                <Button
                  size="small"
                  icon={<QuestionCircleOutlined />}
                  onClick={() => setHelpVisible((v) => !v)}
                >
                  使用帮助
                </Button>
              </div>

              {helpVisible && (
                <Alert
                  type="info"
                  closable
                  onClose={() => setHelpVisible(false)}
                  message="自然语言提单指引"
                  description="直接输入合同号、物资俗称（如 20螺纹钢 / 42.5 水泥）、数量与交期（如“后天”），系统会自动纠偏标准编码并核算合同四项额度。"
                  className="text-xs"
                />
              )}

              {/* Clickable demo prompt chip */}
              <div className="rounded-lg border border-blue-100 bg-blue-50/60 px-3 py-2 text-xs">
                <span className="font-medium text-blue-700">快捷示例（点击填入）：</span>
                <button
                  type="button"
                  onClick={() => setChatInputText(DEMO_NL_PROMPT)}
                  className="ml-1 cursor-pointer border-0 bg-transparent p-0 text-left text-blue-600 underline hover:text-blue-800"
                >
                  {DEMO_NL_PROMPT}
                </button>
              </div>

              {/* Message bubbles */}
              <div className="flex-1 space-y-2.5 overflow-y-auto rounded-lg border border-slate-100 bg-slate-50 p-3">
                {messages.length === 0 ? (
                  <Empty
                    image={Empty.PRESENTED_IMAGE_SIMPLE}
                    description="在下方输入自然语言指令开始智能提单"
                    className="my-12"
                  />
                ) : (
                  messages.map((m) => (
                    <div
                      key={m.id}
                      className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
                    >
                      <div
                        className={`max-w-[88%] whitespace-pre-wrap rounded-xl px-3.5 py-2.5 text-xs leading-relaxed shadow-sm ${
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
              </div>

              {/* Input bar */}
              <div className="flex gap-2">
                <Input.TextArea
                  autoSize={{ minRows: 2, maxRows: 4 }}
                  placeholder="请输入提单指令（例如：给中建八局科技城项目下 200 吨 HRB400E 螺纹钢...）"
                  value={chatInputText}
                  onChange={(e) => setChatInputText(e.target.value)}
                  onPressEnter={(e) => {
                    if (!e.shiftKey) {
                      e.preventDefault();
                      handleSendChat();
                    }
                  }}
                  disabled={isSending}
                />
                <Button
                  type="primary"
                  icon={<SendOutlined />}
                  loading={isSending}
                  className="h-auto px-5"
                  onClick={handleSendChat}
                >
                  发送
                </Button>
              </div>
            </div>
          )}

          {activeInputTab === "ocr" && <OcrBboxViewer />}

          {activeInputTab === "excel" && (
            <div className="flex h-full flex-col gap-3 overflow-y-auto">
              <Upload.Dragger
                accept=".xlsx"
                multiple={false}
                showUploadList={false}
                disabled={uploadingBatch}
                customRequest={async (opts) => {
                  setUploadingBatch(true);
                  try {
                    const res = await batchApi.upload(opts.file as File);
                    setActiveBatchTask(res);
                    message.success(`已解析 ${res.summary.total_rows} 行数据`);
                    opts.onSuccess?.({});
                  } catch (err) {
                    const msg = extractApiErrorMessage(err, "Excel 解析失败");
                    message.error(msg);
                    opts.onError?.(new Error(msg));
                  } finally {
                    setUploadingBatch(false);
                  }
                }}
              >
                <p className="ant-upload-drag-icon">
                  <FileExcelOutlined className="text-emerald-600" />
                </p>
                <p className="ant-upload-text text-sm font-medium">
                  快捷上传 Excel 批量提单文件（.xlsx）
                </p>
                <p className="ant-upload-hint text-xs text-slate-400">
                  解析后可跳转批量导入中心进行行内修复与并发提交
                </p>
              </Upload.Dragger>

              {activeBatchTask && (
                <Card
                  size="small"
                  title={activeBatchTask.original_filename}
                  extra={<span className="text-xs text-slate-400">共 {activeBatchTask.summary.total_rows} 行</span>}
                >
                  <Space wrap className="mb-2">
                    <Tag color="blue">总计 {activeBatchTask.summary.total_rows} 行</Tag>
                    <Tag color="success">通过 {activeBatchTask.summary.valid_rows} 行</Tag>
                    <Tag color="warning">预警 {activeBatchTask.summary.warning_rows} 行</Tag>
                    <Tag color="error">异常 {activeBatchTask.summary.error_rows} 行</Tag>
                    <Tag color="purple">已提交 {activeBatchTask.summary.submitted_rows} 行</Tag>
                  </Space>
                  <div className="max-h-48 space-y-1.5 overflow-y-auto text-xs">
                    {activeBatchTask.rows.map((r) => (
                      <div
                        key={r.row_id}
                        className={`flex items-center justify-between rounded border px-2.5 py-1.5 ${
                          r.status === "error"
                            ? "border-red-200 bg-red-50 text-red-700"
                            : "border-slate-200 bg-slate-50 text-slate-700"
                        }`}
                      >
                        <span className="truncate">
                          第{r.row_number}行 · {r.contract_no || "-"} · {r.std_name || r.raw_material_text || "-"}
                        </span>
                        <Tag
                          color={
                            r.status === "valid"
                              ? "success"
                              : r.status === "warning"
                              ? "warning"
                              : r.status === "submitted"
                              ? "blue"
                              : "error"
                          }
                          className="mr-0 shrink-0"
                        >
                          {r.status === "valid"
                            ? "待提交"
                            : r.status === "warning"
                            ? "超额待特批"
                            : r.status === "submitted"
                            ? r.submitted_order_no || "已提交"
                            : "异常"}
                        </Tag>
                      </div>
                    ))}
                  </div>
                </Card>
              )}

              <Button
                type="primary"
                onClick={() => {
                  setMode("floating-closed");
                  navigate("/batch-import");
                }}
              >
                {activeBatchTask ? "前往批量导入中心处理此表格" : "前往批量导入中心"}
              </Button>
            </div>
          )}
        </div>
      </div>

      {/* Right 58%: Order Draft Preview & Risk Verification Pane */}
      <div className="flex h-full w-full flex-col rounded-xl border border-slate-200 bg-white shadow-sm lg:w-[58%]">
        {/* Top bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-5 py-3">
          <div className="flex items-center gap-2.5">
            <FileTextOutlined className="text-blue-600 text-lg" />
            <span className="text-base font-semibold text-slate-900">
              订单草稿预览与风控核验
            </span>
            {currentDraft ? (
              <OrderStatusTag status={currentDraft.status} />
            ) : (
              <Tag>等待输入</Tag>
            )}
            {currentDraft?.order_no && (
              <Tag color="blue" className="font-mono">
                {currentDraft.order_no}
              </Tag>
            )}
          </div>
          <Button
            icon={<CompressOutlined />}
            onClick={() => {
              setMode("floating-open");
              navigate("/");
            }}
          >
            切换为悬浮窗
          </Button>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {!currentDraft ? (
            <Empty
              className="my-20"
              description="请在左侧通过自然语言对话或上传单据图片生成订单草稿"
            />
          ) : (
            <>
              {/* Red Over-Quota Warning Banner */}
              {currentDraft.is_over_quota && (
                <Alert
                  type="error"
                  showIcon
                  message={`硬性超额预警：本次提单金额超出合同剩余可用额度 ${formatCurrency(
                    currentDraft.over_quota_amount
                  )}`}
                  description={
                    <div className="mt-2 space-y-2">
                      <div className="text-xs">
                        按风控合规要求，超额订单必须填写超额说明后方可提交，提交后将自动流转至“待特批”。
                      </div>
                      <Input
                        placeholder="请输入超额特批说明（必填，如：项目追加采购）"
                        disabled={isLockedSubmitted}
                        value={reasonInput}
                        onChange={(e) => setReasonInput(e.target.value)}
                        onBlur={() => {
                          if (
                            !isLockedSubmitted &&
                            reasonInput.trim() !== (currentDraft.over_quota_reason || "")
                          ) {
                            patchCurrentDraft({
                              over_quota_reason: reasonInput.trim() || null,
                            }).catch(() => undefined);
                          }
                        }}
                      />
                    </div>
                  }
                />
              )}

              {/* Missing / Warning Alert */}
              {(currentDraft.missing_fields.length > 0 ||
                hasWarningCode("past_delivery_date") ||
                hasWarningCode("price_deviation")) && (
                <Alert
                  type="warning"
                  showIcon
                  message="核验提示：存在待确认或告警字段"
                  description={
                    <ul className="m-0 list-disc pl-4 text-xs">
                      {currentDraft.field_warnings
                        .filter((w) => w.code !== "over_quota")
                        .map((w, i) => (
                          <li key={i}>{w.message}</li>
                        ))}
                    </ul>
                  }
                />
              )}

              {/* 4 Contract Fulfillment Quota Cards */}
              <QuotaCards
                quota={currentDraft.contract_quota}
                draftAmount={currentDraft.total_amount}
                isOverQuota={currentDraft.is_over_quota}
              />

              {/* Basic Information Grid */}
              <Card title="订单基本信息与固定业务属性" size="small">
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  <div>
                    <div className="mb-1 text-xs text-slate-500">关联合同编号 *</div>
                    <Tooltip
                      title={isMissingField("contract_no") ? "请选择关联的有效合同" : ""}
                    >
                      <Select
                        className="w-full"
                        disabled={isLockedSubmitted}
                        status={isMissingField("contract_no") ? "error" : undefined}
                        placeholder="请选择合同"
                        value={currentDraft.contract_no || undefined}
                        onChange={(val) =>
                          patchCurrentDraft({ contract_no: val }).catch((e) =>
                            message.error(extractApiErrorMessage(e))
                          )
                        }
                        options={contracts.map((c) => ({
                          value: c.contract_no,
                          label: `${c.contract_no}（${c.counterparty}）`,
                        }))}
                      />
                    </Tooltip>
                  </div>

                  <div>
                    <div className="mb-1 text-xs text-slate-500">期望交货日期 *</div>
                    <Tooltip
                      title={
                        isMissingField("delivery_date")
                          ? "请补充交货日期"
                          : hasWarningCode("past_delivery_date")
                          ? "交货日期早于当天，请确认"
                          : ""
                      }
                    >
                      <DatePicker
                        className="w-full"
                        disabled={isLockedSubmitted}
                        status={
                          isMissingField("delivery_date")
                            ? "error"
                            : hasWarningCode("past_delivery_date")
                            ? "warning"
                            : undefined
                        }
                        value={
                          currentDraft.delivery_date
                            ? dayjs(currentDraft.delivery_date)
                            : null
                        }
                        onChange={(d) =>
                          patchCurrentDraft({
                            delivery_date: d ? d.format("YYYY-MM-DD") : null,
                          }).catch((e) => message.error(extractApiErrorMessage(e)))
                        }
                      />
                    </Tooltip>
                  </div>

                  <div>
                    <div className="mb-1 text-xs text-slate-500">签约单位</div>
                    <Input value={currentDraft.counterparty || "-"} disabled />
                  </div>

                  <div>
                    <div className="mb-1 text-xs text-slate-500">工程项目</div>
                    <Input value={currentDraft.project_name || "-"} disabled />
                  </div>

                  <div>
                    <div className="mb-1 text-xs text-slate-500">收货地址</div>
                    <Input
                      disabled={isLockedSubmitted}
                      value={addressInput}
                      onChange={(e) => setAddressInput(e.target.value)}
                      onBlur={() => {
                        if (
                          !isLockedSubmitted &&
                          addressInput !== (currentDraft.delivery_address || "")
                        ) {
                          patchCurrentDraft({ delivery_address: addressInput }).catch(() => undefined);
                        }
                      }}
                    />
                  </div>

                  <div>
                    <div className="mb-1 text-xs text-slate-500">经办人 / 经办部门</div>
                    <Input
                      value={`${currentDraft.operator_name || user?.full_name || ""}（${
                        currentDraft.dept_name || user?.dept_name || ""
                      }）`}
                      disabled
                    />
                  </div>

                  <div className="md:col-span-2 flex flex-wrap items-center gap-2 pt-1">
                    <span className="text-xs text-slate-500">后端自动注入业务属性：</span>
                    <Tag color="blue">{currentDraft.biz_name}</Tag>
                    <Tag color="cyan">{currentDraft.purchase_mode}</Tag>
                    <Tag color="geekblue">{currentDraft.biz_tag}</Tag>
                  </div>
                </div>
              </Card>

              {/* Material Items Table */}
              <Card
                title="物资产品明细（点击行可定位单据原图坐标，支持行内编辑同步）"
                size="small"
                extra={
                  <span className="text-sm font-semibold text-blue-600">
                    订单总额：{formatCurrency(currentDraft.total_amount)}
                  </span>
                }
              >
                <Table<OrderItem>
                  rowKey="id"
                  size="small"
                  pagination={false}
                  dataSource={currentDraft.items}
                  onRow={(row) => ({
                    onClick: () => setSelectedItemLineNo(row.line_no, row.source_bbox || null),
                    className: `cursor-pointer ${
                      selectedItemLineNo === row.line_no ? "bg-blue-50" : ""
                    }`,
                  })}
                  columns={[
                    { title: "行", dataIndex: "line_no", width: 46 },
                    {
                      title: "标准物料编码",
                      dataIndex: "std_code",
                      width: 145,
                      render: (v: string | null) =>
                        v ? <span className="font-mono text-xs">{v}</span> : <Tag color="error">待匹配</Tag>,
                    },
                    {
                      title: "规范物资名称",
                      render: (_, row) => (
                        <div>
                          <div className="text-xs font-medium text-slate-900">
                            {row.std_name || "-"}
                          </div>
                          {row.is_corrected && row.raw_material_text && (
                            <Tag color="cyan" className="mt-0.5 text-[11px]">
                              {row.raw_material_text} → 已标准化
                            </Tag>
                          )}
                        </div>
                      ),
                    },
                    { title: "品牌规格", dataIndex: "spec", width: 105 },
                    {
                      title: "数量",
                      width: 110,
                      render: (_, row) => (
                        <InputNumber
                          size="small"
                          min={0.01}
                          disabled={isLockedSubmitted || isPatchingDraft}
                          value={Number(row.quantity)}
                          onChange={(val) => {
                            if (val !== null && val > 0) {
                              handleItemPatch(row.line_no, { quantity: val });
                            }
                          }}
                          style={{ width: 90 }}
                        />
                      ),
                    },
                    { title: "单位", dataIndex: "unit", width: 58 },
                    {
                      title: "含税单价(元)",
                      width: 120,
                      render: (_, row) => {
                        const missingPrice =
                          row.tax_price === null || row.tax_price === undefined;
                        return (
                          <InputNumber
                            size="small"
                            min={0.01}
                            disabled={isLockedSubmitted || isPatchingDraft}
                            status={missingPrice ? "error" : undefined}
                            placeholder="必填"
                            value={
                              row.tax_price !== null && row.tax_price !== undefined
                                ? Number(row.tax_price)
                                : null
                            }
                            onChange={(val) => {
                              handleItemPatch(row.line_no, { tax_price: val });
                            }}
                            style={{ width: 100 }}
                          />
                        );
                      },
                    },
                    {
                      title: "行小计",
                      dataIndex: "line_amount",
                      width: 115,
                      align: "right",
                      render: (v: string) => (
                        <span className="font-semibold">{formatCurrency(v)}</span>
                      ),
                    },
                  ]}
                />
              </Card>
            </>
          )}
        </div>

        {/* Bottom Action Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50 px-5 py-3">
          <div className="text-xs text-slate-500">
            {isLockedSubmitted ? (
              <span className="flex items-center gap-1.5 font-medium text-emerald-600">
                <CheckCircleOutlined />
                已提交生成正式单据：{currentDraft?.order_no}
              </span>
            ) : (
              "所有字段变更均实时回写草稿并重算合同履约额度"
            )}
          </div>
          <Space>
            {isLockedSubmitted && currentDraft ? (
              <Button type="primary" onClick={() => setDetailDrawerOpen(true)}>
                查看订单详情
              </Button>
            ) : (
              <>
                <Button
                  icon={<SaveOutlined />}
                  disabled={!currentDraft || isSubmitting}
                  loading={isPatchingDraft}
                  onClick={handleSaveDraft}
                >
                  暂存草稿
                </Button>
                <Button
                  type="primary"
                  icon={<SendOutlined />}
                  disabled={!currentDraft || isLockedSubmitted}
                  loading={isSubmitting}
                  onClick={handleSubmitOrder}
                >
                  一键提单
                </Button>
              </>
            )}
          </Space>
        </div>
      </div>

      <OrderDrawer
        orderId={currentDraft?.id || null}
        open={detailDrawerOpen}
        onClose={() => setDetailDrawerOpen(false)}
      />
    </div>
  );
}
