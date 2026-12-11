import { PlusOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import { Button, Card, Input, Select, Space, Table, Tag } from "antd";
import dayjs from "dayjs";
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { extractApiErrorMessage } from "../api/client";
import { ordersApi } from "../api/endpoints";
import { notify as message } from "../utils/notify";
import { OrderDrawer } from "../components/OrderDrawer";
import {
  OrderStatusTag,
  OrderTypeTag,
  SourceTypeTag,
  formatCurrency,
} from "../components/StatusBadges";
import { useAssistantStore } from "../stores/useAssistantStore";
import type { OrderSummary } from "../types";

const STATUS_CAPSULES = [
  { key: "", label: "全部状态" },
  { key: "pending_approval", label: "待审批" },
  { key: "pending_special_approval", label: "待特批" },
  { key: "approved", label: "已审核通过" },
  { key: "returned_for_edit", label: "已退回修改" },
  { key: "rejected", label: "已驳回" },
  { key: "draft", label: "草稿" },
];

export function OrderCenterPage() {
  const navigate = useNavigate();
  const { ordersRefreshToken, latestSubmittedOrderId, setMode } = useAssistantStore();

  const [orderType, setOrderType] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [contractNo, setContractNo] = useState<string>("");
  const [keyword, setKeyword] = useState<string>("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(15);

  const [loading, setLoading] = useState(false);
  const [orders, setOrders] = useState<OrderSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [drawerOrderId, setDrawerOrderId] = useState<string | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);

  const fetchOrders = useCallback(async () => {
    setLoading(true);
    try {
      const data = await ordersApi.list({
        type: orderType || undefined,
        status: statusFilter || undefined,
        contract_no: contractNo.trim() || undefined,
        keyword: keyword.trim() || undefined,
        page,
        page_size: pageSize,
      });
      setOrders(data.items);
      setTotal(data.total);
    } catch (err) {
      message.error(extractApiErrorMessage(err, "加载订单列表失败"));
    } finally {
      setLoading(false);
    }
  }, [orderType, statusFilter, contractNo, keyword, page, pageSize]);

  useEffect(() => {
    fetchOrders();
  }, [fetchOrders, ordersRefreshToken]);

  const openDetail = (orderId: string) => {
    setDrawerOrderId(orderId);
    setDrawerOpen(true);
  };

  return (
    <div className="mx-auto max-w-[1440px] space-y-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="m-0 text-xl font-semibold text-slate-900">商贸订单中心</h1>
          <p className="m-0 mt-0.5 text-xs text-slate-500">
            实时展示本部门销售/采购正式单据与草稿流水，支持多维筛选、审批与审计追溯
          </p>
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={fetchOrders} loading={loading}>
            刷新列表
          </Button>
          <Button
            type="primary"
            icon={<PlusOutlined />}
            onClick={() => {
              setMode("fullscreen");
              navigate("/workbench");
            }}
          >
            新建智能提单
          </Button>
        </Space>
      </div>

      <Card size="small" className="shadow-sm">
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            {STATUS_CAPSULES.map((cap) => {
              const active = statusFilter === cap.key;
              return (
                <Button
                  key={cap.key || "all"}
                  size="small"
                  type={active ? "primary" : "default"}
                  shape="round"
                  onClick={() => {
                    setStatusFilter(cap.key);
                    setPage(1);
                  }}
                >
                  {cap.label}
                </Button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <Select
              value={orderType}
              onChange={(v) => {
                setOrderType(v);
                setPage(1);
              }}
              style={{ width: 140 }}
              options={[
                { value: "", label: "全部类型" },
                { value: "sales", label: "销售订单" },
                { value: "purchase", label: "采购订单" },
              ]}
            />
            <Input
              placeholder="按合同号筛选，如 2026-WZ-089"
              value={contractNo}
              onChange={(e) => {
                setContractNo(e.target.value);
                setPage(1);
              }}
              allowClear
              style={{ width: 220 }}
            />
            <Input
              placeholder="搜索单号 / 签约单位 / 工程项目 / 经办人"
              prefix={<SearchOutlined className="text-slate-400" />}
              value={keyword}
              onChange={(e) => {
                setKeyword(e.target.value);
                setPage(1);
              }}
              onPressEnter={fetchOrders}
              allowClear
              style={{ width: 300 }}
            />
          </div>
        </div>
      </Card>

      <Card size="small" className="shadow-sm">
        <Table<OrderSummary>
          rowKey="id"
          loading={loading}
          dataSource={orders}
          scroll={{ x: 1220 }}
          rowClassName={(record) =>
            record.id === latestSubmittedOrderId ? "row-highlight-latest" : ""
          }
          onRow={(record) => ({
            onClick: () => openDetail(record.id),
            className: "cursor-pointer",
          })}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (t) => `共 ${t} 笔订单`,
            onChange: (p, ps) => {
              setPage(p);
              setPageSize(ps);
            },
          }}
          columns={[
            {
              title: "单据编号",
              dataIndex: "order_no",
              width: 210,
              render: (v: string | null, row) =>
                v ? (
                  <span className="font-mono font-medium text-blue-600">{v}</span>
                ) : (
                  <span className="text-xs text-slate-400">草稿 ({row.id.slice(0, 8)})</span>
                ),
            },
            {
              title: "类型",
              dataIndex: "order_type",
              width: 96,
              render: (v: string) => <OrderTypeTag orderType={v} />,
            },
            {
              title: "合同编号",
              dataIndex: "contract_no",
              width: 135,
              render: (v: string | null) => v || "-",
            },
            {
              title: "签约单位",
              dataIndex: "counterparty",
              width: 200,
              ellipsis: true,
              render: (v: string | null) => v || "-",
            },
            {
              title: "工程项目",
              dataIndex: "project_name",
              width: 160,
              ellipsis: true,
              render: (v: string | null) => v || "-",
            },
            {
              title: "订单总额",
              dataIndex: "total_amount",
              width: 135,
              align: "right",
              render: (v: string) => <span className="font-semibold">{formatCurrency(v)}</span>,
            },
            {
              title: "超额标识",
              dataIndex: "is_over_quota",
              width: 105,
              render: (flag: boolean, row) =>
                flag ? (
                  <Tag color="error">超额 {formatCurrency(row.over_quota_amount)}</Tag>
                ) : (
                  <Tag color="success">额度正常</Tag>
                ),
            },
            {
              title: "来源",
              dataIndex: "source_type",
              width: 105,
              render: (v: string) => <SourceTypeTag sourceType={v} />,
            },
            {
              title: "状态",
              dataIndex: "status",
              width: 115,
              render: (v: string) => <OrderStatusTag status={v} />,
            },
            {
              title: "经办人",
              dataIndex: "operator_name",
              width: 110,
            },
            {
              title: "创建时间",
              dataIndex: "created_at",
              width: 165,
              render: (v: string) => dayjs(v).format("YYYY-MM-DD HH:mm"),
            },
            {
              title: "操作",
              width: 90,
              fixed: "right",
              render: (_, row) => (
                <Button
                  type="link"
                  size="small"
                  onClick={(e) => {
                    e.stopPropagation();
                    openDetail(row.id);
                  }}
                >
                  查看详情
                </Button>
              ),
            },
          ]}
        />
      </Card>

      <OrderDrawer
        orderId={drawerOrderId}
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        onReviewed={() => {
          fetchOrders();
        }}
      />
    </div>
  );
}
