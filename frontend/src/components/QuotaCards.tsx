import { Progress, Tag } from "antd";
import type { ContractQuotaSnapshot } from "../types";
import { formatCurrency } from "./StatusBadges";

interface QuotaCardsProps {
  quota?: ContractQuotaSnapshot | null;
  draftAmount?: string | number | null;
  isOverQuota?: boolean;
  compact?: boolean;
}

export function QuotaCards({
  quota,
  draftAmount,
  isOverQuota = false,
  compact = false,
}: QuotaCardsProps) {
  if (!quota) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-3 text-xs text-slate-500">
        尚未关联有效合同，关联合同后将实时展示四项履约额度指标。
      </div>
    );
  }

  const totalAmt = Math.max(Number(quota.total_amount) || 0, 1);
  const usedAmt = Number(quota.used_amount) || 0;
  const remAmt = Number(quota.remaining_amount) || 0;
  const curDraftAmt = Number(draftAmount ?? 0) || 0;

  const basePercent = Math.min(100, Math.round((usedAmt / totalAmt) * 100));
  const projectedPercent = Math.min(100, Math.round(((usedAmt + curDraftAmt) / totalAmt) * 100));

  const cards = [
    {
      label: "累计已下订单数",
      value: `${quota.used_order_count} / ${quota.max_order_count} 笔`,
      sub: "合同上限校验",
      danger: false,
    },
    {
      label: "累计已下金额",
      value: formatCurrency(quota.used_amount),
      sub: `合同总额 ${formatCurrency(quota.total_amount)}`,
      danger: false,
    },
    {
      label: "剩余可下订单数",
      value: `${quota.remaining_order_count} 笔`,
      sub: quota.remaining_order_count <= 0 ? "已达笔数上限" : "笔数额度充足",
      danger: quota.remaining_order_count <= 0,
    },
    {
      label: "剩余可下金额",
      value: formatCurrency(remAmt),
      sub: isOverQuota ? "本次提单超出可用额度" : "额度核验通过",
      danger: isOverQuota || remAmt <= 0,
    },
  ];

  return (
    <div className="space-y-2.5">
      <div className={`grid gap-2.5 ${compact ? "grid-cols-2" : "grid-cols-2 xl:grid-cols-4"}`}>
        {cards.map((card) => (
          <div
            key={card.label}
            className={`rounded-lg border px-3 py-2.5 transition-colors ${
              card.danger
                ? "border-red-300 bg-red-50/80"
                : "border-slate-200 bg-white"
            }`}
          >
            <div className="text-xs text-slate-500">{card.label}</div>
            <div
              className={`mt-1 truncate font-semibold ${
                compact ? "text-sm" : "text-base"
              } ${card.danger ? "text-red-600" : "text-slate-900"}`}
            >
              {card.value}
            </div>
            <div className={`mt-0.5 text-[11px] ${card.danger ? "text-red-500" : "text-slate-400"}`}>
              {card.sub}
            </div>
          </div>
        ))}
      </div>

      <div className="rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-2">
        <div className="mb-1 flex items-center justify-between text-xs">
          <span className="text-slate-600">
            合同额度占用情况（{quota.contract_no}）
          </span>
          <span className="flex items-center gap-1.5">
            {curDraftAmt > 0 && (
              <Tag color={isOverQuota ? "error" : "processing"} className="mr-0">
                本次占用 {formatCurrency(curDraftAmt)}
              </Tag>
            )}
            <span className={isOverQuota ? "font-medium text-red-600" : "text-slate-600"}>
              已用 {basePercent}% → 预计 {projectedPercent}%
            </span>
          </span>
        </div>
        <Progress
          percent={projectedPercent}
          success={{ percent: basePercent }}
          status={isOverQuota ? "exception" : "active"}
          showInfo={false}
          size="small"
        />
      </div>
    </div>
  );
}
