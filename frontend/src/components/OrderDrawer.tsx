import {
  Alert,
  Button,
  Descriptions,
  Divider,
  Drawer,
  Input,
  Space,
  Spin,
  Table,
  Tag,
  Timeline,
  Typography,
} from "antd";
import { CheckCircleOutlined, CloseCircleOutlined, RollbackOutlined } from "@ant-design/icons";
import dayjs from "dayjs";
import { useEffect, useState } from "react";
import { extractApiErrorMessage } from "../api/client";
import { ordersApi } from "../api/endpoints";
import { useAuthStore } from "../stores/useAuthStore";
import type { AuditLog, OrderDetail, OrderItem } from "../types";
import { notify as message } from "../utils/notify";
import { QuotaCards } from "./QuotaCards";
import {
  AUDIT_ACTION_LABELS,
  OrderStatusTag,
  OrderTypeTag,
  SourceTypeTag,
  formatCurrency,
} from "./StatusBadges";

interface OrderDrawerProps {
  orderId: string | null;
  open: boolean;
  onClose: () => void;
  onReviewed?: (updated: OrderDetail) => void;
}

export function OrderDrawer({ orderId, open, onClose, onReviewed }: OrderDrawerProps) {
  const user = useAuthStore((s) => s.user);
  const [loading, setLoading] = useState(false);
  const [detail, setDetail] = useState<OrderDetail | null>(null);
  const [reviewComment, setReviewComment] = useState("");
  const [submittingReview, setSubmittingReview] = useState(false);

  useEffect(() => {
    if (!open || !orderId) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setReviewComment("");
    ordersApi
      .getDetail(orderId)
      .then((res) => {
        if (!cancelled) setDetail(res);
      })
      .catch((err) => {
        if (!cancelled) {
          message.error(extractApiErrorMessage(err, "加载订单详情失败"));
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [open, orderId]);

  const canReview =
    user?.role === "approver" &&
    detail &&
    (detail.status === "pending_approval" || detail.status === "pending_special_approval");

  const handleReview = async (action: "approve" | "return_for_edit" | "reject") => {
    if (!detail) return;
    if ((action === "return_for_edit" || action === "reject") && !reviewComment.trim()) {
      message.warning("退回修改或驳回时请填写审核意见");
      return;
    }
    setSubmittingReview(true);
    try {
      const updated = await ordersApi.review(detail.id, action, reviewComment.trim());
      setDetail(updated);
      message.success(
        action === "approve" ? "已审核通过" : action === "return_for_edit" ? "已退回修改" : "已驳回订单"
      );
      onReviewed?.(updated);
    } catch (err) {
      message.error(extractApiErrorMessage(err, "审核操作失败"));
    } finally {
      setSubmittingReview(false);
    }
  };

  return (
    <Drawer
      title={
        <div className="flex items-center gap-2">
          <span>订单详情与审计追溯</span>
          {detail?.order_no && <Tag color="blue">{detail.order_no}</Tag>}
          {detail && <OrderStatusTag status={detail.status} />}
        </div>
      }
      width={780}
      open={open}
      onClose={onClose}
      destroyOnClose
    >
      {loading ? (
        <div className="flex h-64 flex-col items-center justify-center gap-2 text-xs text-slate-500">
          <Spin />
          <span>加载订单详情中...</span>
        </div>
      ) : detail ? (
        <div className="space-y-5">
          {detail.is_over_quota && (
            <Alert
              type="error"
              showIcon
              message={`超额特批单据：超出合同可用额度 ${formatCurrency(detail.over_quota_amount)}`}
              description={
                detail.over_quota_reason
                  ? `超额说明：${detail.over_quota_reason}`
                  : "未填写超额说明"
              }
            />
          )}

          <Descriptions title="订单主档与固定业务属性" bordered size="small" column={2}>
            <Descriptions.Item label="单据编号">
              {detail.order_no || <span className="text-slate-400">草稿未生成单号</span>}
            </Descriptions.Item>
            <Descriptions.Item label="单据类型">
              <Space>
                <OrderTypeTag orderType={detail.order_type} />
                <SourceTypeTag sourceType={detail.source_type} />
              </Space>
            </Descriptions.Item>
            <Descriptions.Item label="关联合同">{detail.contract_no || "-"}</Descriptions.Item>
            <Descriptions.Item label="签约单位">{detail.counterparty || "-"}</Descriptions.Item>
            <Descriptions.Item label="工程项目">{detail.project_name || "-"}</Descriptions.Item>
            <Descriptions.Item label="送货地址">{detail.delivery_address || "-"}</Descriptions.Item>
            <Descriptions.Item label="期望交期">{detail.delivery_date || "-"}</Descriptions.Item>
            <Descriptions.Item label="订单总额">
              <span className="font-semibold text-blue-600">
                {formatCurrency(detail.total_amount)}
              </span>
            </Descriptions.Item>
            <Descriptions.Item label="业务属性">
              <Space size={4} wrap>
                <Tag>{detail.biz_name}</Tag>
                <Tag>{detail.purchase_mode}</Tag>
                <Tag>{detail.biz_tag}</Tag>
              </Space>
            </Descriptions.Item>
            <Descriptions.Item label="经办人 / 部门">
              {detail.operator_name}（{detail.dept_name}）
            </Descriptions.Item>
            {detail.reviewer_name && (
              <Descriptions.Item label="审批结果" span={2}>
                <span>
                  {detail.reviewer_name}：{detail.review_comment || "已处理"}
                  {detail.reviewed_at &&
                    `（${dayjs(detail.reviewed_at).format("YYYY-MM-DD HH:mm:ss")}）`}
                </span>
              </Descriptions.Item>
            )}
          </Descriptions>

          <div>
            <div className="mb-2 text-sm font-semibold text-slate-800">关联合同履约额度快照</div>
            <QuotaCards
              quota={detail.contract_quota}
              draftAmount={detail.total_amount}
              isOverQuota={detail.is_over_quota}
              compact
            />
          </div>

          <div>
            <div className="mb-2 text-sm font-semibold text-slate-800">物资产品明细</div>
            <Table<OrderItem>
              rowKey="id"
              size="small"
              pagination={false}
              dataSource={detail.items}
              columns={[
                { title: "行", dataIndex: "line_no", width: 48 },
                { title: "标准编码", dataIndex: "std_code", width: 150 },
                {
                  title: "标准品名 / 纠错对比",
                  render: (_, row) => (
                    <div>
                      <div className="font-medium text-slate-800">{row.std_name || "-"}</div>
                      {row.is_corrected && row.raw_material_text && (
                        <Tag color="cyan" className="mt-1 text-[11px]">
                          {row.raw_material_text} → 已标准化
                        </Tag>
                      )}
                    </div>
                  ),
                },
                { title: "规格", dataIndex: "spec", width: 110 },
                {
                  title: "数量",
                  width: 90,
                  render: (_, row) => `${Number(row.quantity)} ${row.unit}`,
                },
                {
                  title: "含税单价",
                  dataIndex: "tax_price",
                  width: 100,
                  render: (v: string | null) => (v ? formatCurrency(v) : "-"),
                },
                {
                  title: "行小计",
                  dataIndex: "line_amount",
                  width: 115,
                  render: (v: string) => <span className="font-medium">{formatCurrency(v)}</span>,
                },
              ]}
            />
          </div>

          <div>
            <div className="mb-2 text-sm font-semibold text-slate-800">操作审计与全流程追溯</div>
            {detail.audit_logs.length === 0 ? (
              <div className="text-xs text-slate-400">暂无审计记录</div>
            ) : (
              <Timeline
                items={detail.audit_logs.map((log: AuditLog) => ({
                  color: log.over_quota_flag ? "red" : "blue",
                  children: (
                    <div className="space-y-1 text-xs">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-slate-800">
                          {AUDIT_ACTION_LABELS[log.action] || log.action}
                        </span>
                        <Tag>{log.operator_name}</Tag>
                        {log.over_quota_flag && <Tag color="error">超额标记</Tag>}
                        <span className="text-slate-400">
                          {dayjs(log.created_at).format("YYYY-MM-DD HH:mm:ss")}
                        </span>
                      </div>
                      {log.raw_input_text && (
                        <div className="rounded bg-slate-50 px-2 py-1 text-slate-600">
                          输入原文：{log.raw_input_text}
                        </div>
                      )}
                      {log.file_sha256 && (
                        <div className="font-mono text-[11px] text-slate-500">
                          文件 SHA-256：{log.file_sha256}
                        </div>
                      )}
                      {typeof log.detail?.comment === "string" && log.detail.comment && (
                        <div className="text-slate-600">意见：{log.detail.comment}</div>
                      )}
                    </div>
                  ),
                }))}
              />
            )}
          </div>

          {canReview && (
            <>
              <Divider />
              <div className="rounded-lg border border-blue-200 bg-blue-50/50 p-4 space-y-3">
                <Typography.Text strong>审批人审核操作</Typography.Text>
                <Input.TextArea
                  rows={2}
                  placeholder="请输入审核意见（退回修改或驳回时必填）"
                  value={reviewComment}
                  onChange={(e) => setReviewComment(e.target.value)}
                />
                <Space>
                  <Button
                    type="primary"
                    icon={<CheckCircleOutlined />}
                    loading={submittingReview}
                    onClick={() => handleReview("approve")}
                  >
                    审核通过
                  </Button>
                  <Button
                    icon={<RollbackOutlined />}
                    loading={submittingReview}
                    onClick={() => handleReview("return_for_edit")}
                  >
                    退回修改
                  </Button>
                  <Button
                    danger
                    icon={<CloseCircleOutlined />}
                    loading={submittingReview}
                    onClick={() => handleReview("reject")}
                  >
                    驳回
                  </Button>
                </Space>
              </div>
            </>
          )}
        </div>
      ) : null}
    </Drawer>
  );
}
