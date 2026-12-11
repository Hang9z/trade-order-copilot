import { Tag } from "antd";

export const ORDER_STATUS_META: Record<string, { label: string; color: string }> = {
  draft: { label: "草稿未提交", color: "default" },
  pending_confirm: { label: "待确认", color: "gold" },
  pending_approval: { label: "待审批", color: "processing" },
  pending_special_approval: { label: "待特批", color: "error" },
  approved: { label: "已审核通过", color: "success" },
  returned_for_edit: { label: "已退回修改", color: "warning" },
  rejected: { label: "已驳回", color: "red" },
};

export const ORDER_TYPE_META: Record<string, { label: string; color: string }> = {
  sales: { label: "销售订单", color: "blue" },
  purchase: { label: "采购订单", color: "cyan" },
};

export const SOURCE_TYPE_META: Record<string, { label: string; color: string }> = {
  chat: { label: "对话提单", color: "geekblue" },
  ocr: { label: "单据 OCR", color: "purple" },
  excel: { label: "Excel 批量", color: "green" },
  manual: { label: "手工创建", color: "default" },
};

export const ROLE_LABELS: Record<string, string> = {
  operator: "业务经办人",
  approver: "业务审批人",
  admin: "系统管理员",
};

export const AUDIT_ACTION_LABELS: Record<string, string> = {
  "auth.login": "账号登录",
  "chat.extract": "对话语义抽取",
  "ocr.parse": "OCR 三级解析",
  "ocr.apply_to_draft": "OCR 应用生成草稿",
  "batch.upload": "Excel 批量解析",
  "order.submit": "提交正式订单",
  "order.review.approve": "审批通过",
  "order.review.return_for_edit": "审批退回修改",
  "order.review.reject": "审批驳回",
  "admin.contract.create": "管理员新增合同",
  "admin.contract.update": "管理员调整合同",
  "admin.contract.delete": "管理员删除合同",
  "admin.material.create": "管理员新增物料",
  "admin.material.update": "管理员更新物料词典",
  "admin.material.delete": "管理员删除物料",
  "admin.config.update": "管理员更新系统配置",
  "admin.demo.reset": "重置演示数据",
};

export function OrderStatusTag({ status }: { status: string }) {
  const meta = ORDER_STATUS_META[status] || { label: status, color: "default" };
  return <Tag color={meta.color}>{meta.label}</Tag>;
}

export function OrderTypeTag({ orderType }: { orderType: string }) {
  const meta = ORDER_TYPE_META[orderType] || { label: orderType, color: "default" };
  return <Tag color={meta.color}>{meta.label}</Tag>;
}

export function SourceTypeTag({ sourceType }: { sourceType: string }) {
  const meta = SOURCE_TYPE_META[sourceType] || { label: sourceType, color: "default" };
  return <Tag color={meta.color}>{meta.label}</Tag>;
}

export function formatCurrency(value?: string | number | null): string {
  const num = Number(value ?? 0);
  if (Number.isNaN(num)) return "¥0.00";
  return `¥${num.toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}
