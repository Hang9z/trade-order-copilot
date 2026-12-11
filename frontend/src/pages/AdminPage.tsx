import {
  DeleteOutlined,
  DownloadOutlined,
  EditOutlined,
  PlusOutlined,
  ReloadOutlined,
  SaveOutlined,
  SearchOutlined,
} from "@ant-design/icons";
import {
  Alert,
  Button,
  Card,
  DatePicker,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Progress,
  Select,
  Space,
  Switch,
  Table,
  Tabs,
  Tag,
} from "antd";
import dayjs from "dayjs";
import { useCallback, useEffect, useState } from "react";
import { extractApiErrorMessage } from "../api/client";
import { adminApi } from "../api/endpoints";
import { AUDIT_ACTION_LABELS, formatCurrency } from "../components/StatusBadges";
import { useAssistantStore } from "../stores/useAssistantStore";
import type { AuditLog, Contract, Material, SystemConfigItem } from "../types";
import { notify as message } from "../utils/notify";

const DEPT_OPTIONS = [
  { value: "DEPT_EAST", label: "DEPT_EAST（华东物资经营部）", name: "华东物资经营部" },
  { value: "DEPT_SOUTH", label: "DEPT_SOUTH（华南物资经营部）", name: "华南物资经营部" },
  { value: "DEPT_HQ", label: "DEPT_HQ（集团信息中心）", name: "集团信息中心" },
];

export function AdminPage() {
  const triggerOrdersRefresh = useAssistantStore((s) => s.triggerOrdersRefresh);

  // Tab 1: Contracts
  const [contracts, setContracts] = useState<Contract[]>([]);
  const [contractsLoading, setContractsLoading] = useState(false);
  const [contractModalOpen, setContractModalOpen] = useState(false);
  const [editingContract, setEditingContract] = useState<Contract | null>(null);
  const [contractForm] = Form.useForm();

  // Tab 2: Materials
  const [materials, setMaterials] = useState<Material[]>([]);
  const [materialsLoading, setMaterialsLoading] = useState(false);
  const [materialModalOpen, setMaterialModalOpen] = useState(false);
  const [editingMaterial, setEditingMaterial] = useState<Material | null>(null);
  const [aliasList, setAliasList] = useState<string[]>([]);
  const [aliasInput, setAliasInput] = useState("");
  const [materialForm] = Form.useForm();

  // Tab 3: Configs
  const [configsLoading, setConfigsLoading] = useState(false);
  const [savingConfigs, setSavingConfigs] = useState(false);
  const [configForm] = Form.useForm();

  // Tab 4: Audit Logs
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [auditTotal, setAuditTotal] = useState(0);
  const [auditPage, setAuditPage] = useState(1);
  const [auditPageSize, setAuditPageSize] = useState(15);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditOperator, setAuditOperator] = useState("");
  const [auditAction, setAuditAction] = useState("");
  const [auditOverQuota, setAuditOverQuota] = useState<string>("");
  const [auditOrderNo, setAuditOrderNo] = useState("");
  const [auditRange, setAuditRange] = useState<[dayjs.Dayjs | null, dayjs.Dayjs | null] | null>(
    null
  );

  // Tab 5: Demo Reset
  const [resettingDemo, setResettingDemo] = useState(false);

  const loadContracts = useCallback(async () => {
    setContractsLoading(true);
    try {
      setContracts(await adminApi.listContracts());
    } catch (err) {
      message.error(extractApiErrorMessage(err, "加载合同台账失败"));
    } finally {
      setContractsLoading(false);
    }
  }, []);

  const loadMaterials = useCallback(async () => {
    setMaterialsLoading(true);
    try {
      setMaterials(await adminApi.listMaterials());
    } catch (err) {
      message.error(extractApiErrorMessage(err, "加载物料词典失败"));
    } finally {
      setMaterialsLoading(false);
    }
  }, []);

  const hydrateConfigForm = useCallback(
    (items: SystemConfigItem[]) => {
      const byKey = Object.fromEntries(items.map((i) => [i.config_key, i.config_value]));
      const priceCfg = byKey["risk.price_deviation_threshold_pct"] || {};
      const quotaCfg = byKey["risk.over_quota_policy"] || {};
      const mockCfg = byKey["ai.mock_mode"] || {};
      const pipeCfg = byKey["ai.pipeline_settings"] || {};
      const epCfg = byKey["ai.endpoints"] || {};

      configForm.setFieldsValue({
        default_pct: Number(priceCfg.default_pct ?? 15),
        hard_warning_pct: Number(priceCfg.hard_warning_pct ?? 25),
        warning_threshold_pct: Number(quotaCfg.warning_threshold_pct ?? 85),
        require_reason: Boolean(quotaCfg.require_reason ?? true),
        mock_mode: Boolean(mockCfg.enabled ?? true),
        fuzzy_match_threshold: Number(pipeCfg.fuzzy_match_threshold ?? 0.85),
        vlm_fallback_enabled: Boolean(pipeCfg.vlm_fallback_enabled ?? true),
        mineru_api_url: String(epCfg.mineru_api_url ?? "https://mineru.net/api/v4"),
        mineru_api_key: String(epCfg.mineru_api_key ?? ""),
        llm_base_url: String(epCfg.llm_base_url ?? "https://api.deepseek.com/v1"),
        llm_model: String(epCfg.llm_model ?? "deepseek-chat"),
        llm_api_key: String(epCfg.llm_api_key ?? ""),
        vlm_base_url: String(epCfg.vlm_base_url ?? ""),
        vlm_model: String(epCfg.vlm_model ?? ""),
        vlm_api_key: String(epCfg.vlm_api_key ?? ""),
      });
    },
    [configForm]
  );

  const loadConfigs = useCallback(async () => {
    setConfigsLoading(true);
    try {
      const items = await adminApi.getConfigs();
      hydrateConfigForm(items);
    } catch (err) {
      message.error(extractApiErrorMessage(err, "加载系统配置失败"));
    } finally {
      setConfigsLoading(false);
    }
  }, [hydrateConfigForm]);

  const loadAuditLogs = useCallback(async () => {
    setAuditLoading(true);
    try {
      const data = await adminApi.listAuditLogs({
        operator: auditOperator.trim() || undefined,
        action: auditAction || undefined,
        over_quota_flag:
          auditOverQuota === "true" ? true : auditOverQuota === "false" ? false : undefined,
        order_no: auditOrderNo.trim() || undefined,
        start_time: auditRange?.[0]?.startOf("day").toISOString(),
        end_time: auditRange?.[1]?.endOf("day").toISOString(),
        page: auditPage,
        page_size: auditPageSize,
      });
      setAuditLogs(data.items);
      setAuditTotal(data.total);
    } catch (err) {
      message.error(extractApiErrorMessage(err, "加载审计日志失败"));
    } finally {
      setAuditLoading(false);
    }
  }, [
    auditOperator,
    auditAction,
    auditOverQuota,
    auditOrderNo,
    auditRange,
    auditPage,
    auditPageSize,
  ]);

  useEffect(() => {
    loadContracts();
    loadMaterials();
    loadConfigs();
    loadAuditLogs();
  }, [loadContracts, loadMaterials, loadConfigs, loadAuditLogs]);

  // Contract handlers
  const openContractModal = (contract?: Contract) => {
    setEditingContract(contract || null);
    if (contract) {
      contractForm.setFieldsValue({
        ...contract,
        total_amount: Number(contract.total_amount),
        used_amount: Number(contract.used_amount),
      });
    } else {
      contractForm.resetFields();
      contractForm.setFieldsValue({
        contract_type: "sales",
        dept_id: "DEPT_EAST",
        dept_name: "华东物资经营部",
        used_amount: 0,
        used_order_count: 0,
        max_order_count: 10,
        status: "active",
      });
    }
    setContractModalOpen(true);
  };

  const handleSaveContract = async () => {
    try {
      const values = await contractForm.validateFields();
      const deptObj = DEPT_OPTIONS.find((d) => d.value === values.dept_id);
      const payload = {
        ...values,
        dept_name: deptObj ? deptObj.name : values.dept_name,
      };
      if (editingContract) {
        await adminApi.updateContract(editingContract.id, payload);
        message.success(`合同 ${editingContract.contract_no} 已更新`);
      } else {
        await adminApi.createContract(payload);
        message.success(`合同 ${values.contract_no} 创建成功`);
      }
      setContractModalOpen(false);
      await Promise.all([loadContracts(), loadAuditLogs()]);
    } catch (err) {
      if (err && typeof err === "object" && "errorFields" in err) return;
      message.error(extractApiErrorMessage(err, "保存合同失败"));
    }
  };

  const handleResetContractQuota = async (c: Contract) => {
    try {
      await adminApi.updateContract(c.id, { used_amount: 0, used_order_count: 0 });
      message.success(`合同 ${c.contract_no} 已用额度已重置为 0`);
      await Promise.all([loadContracts(), loadAuditLogs()]);
    } catch (err) {
      message.error(extractApiErrorMessage(err, "重置合同额度失败"));
    }
  };

  const handleDeleteContract = async (c: Contract) => {
    try {
      await adminApi.deleteContract(c.id);
      message.success(`合同 ${c.contract_no} 已删除`);
      await Promise.all([loadContracts(), loadAuditLogs()]);
    } catch (err) {
      message.error(extractApiErrorMessage(err, "删除合同失败"));
    }
  };

  // Material handlers
  const openMaterialModal = (mat?: Material) => {
    setEditingMaterial(mat || null);
    setAliasInput("");
    if (mat) {
      setAliasList([...(mat.aliases || [])]);
      materialForm.setFieldsValue({
        ...mat,
        fair_price: Number(mat.fair_price),
        price_tolerance_pct: Number(mat.price_tolerance_pct),
      });
    } else {
      setAliasList([]);
      materialForm.resetFields();
      materialForm.setFieldsValue({
        unit: "吨",
        price_tolerance_pct: 15,
        is_active: true,
      });
    }
    setMaterialModalOpen(true);
  };

  const handleAddAlias = () => {
    const trimmed = aliasInput.trim();
    if (!trimmed) return;
    if (!aliasList.includes(trimmed)) {
      setAliasList((prev) => [...prev, trimmed]);
    }
    setAliasInput("");
  };

  const handleSaveMaterial = async () => {
    try {
      const values = await materialForm.validateFields();
      const payload = { ...values, aliases: aliasList };
      if (editingMaterial) {
        await adminApi.updateMaterial(editingMaterial.id, payload);
        message.success(`物料 ${editingMaterial.std_code} 已更新，俗称映射即时生效`);
      } else {
        await adminApi.createMaterial(payload);
        message.success(`物料 ${values.std_code} 创建成功`);
      }
      setMaterialModalOpen(false);
      await Promise.all([loadMaterials(), loadAuditLogs()]);
    } catch (err) {
      if (err && typeof err === "object" && "errorFields" in err) return;
      message.error(extractApiErrorMessage(err, "保存物料失败"));
    }
  };

  const handleDeleteMaterial = async (mat: Material) => {
    try {
      await adminApi.deleteMaterial(mat.id);
      message.success(`物料 ${mat.std_code} 已删除`);
      await Promise.all([loadMaterials(), loadAuditLogs()]);
    } catch (err) {
      message.error(extractApiErrorMessage(err, "删除物料失败"));
    }
  };

  // Config handler
  const handleSaveConfigs = async () => {
    try {
      const v = await configForm.validateFields();
      setSavingConfigs(true);
      const updated = await adminApi.updateConfigs([
        {
          config_key: "risk.price_deviation_threshold_pct",
          category: "risk",
          config_value: {
            default_pct: Number(v.default_pct),
            hard_warning_pct: Number(v.hard_warning_pct),
          },
        },
        {
          config_key: "risk.over_quota_policy",
          category: "risk",
          config_value: {
            require_reason: Boolean(v.require_reason),
            route_to_status: "pending_special_approval",
            warning_threshold_pct: Number(v.warning_threshold_pct),
          },
        },
        {
          config_key: "ai.mock_mode",
          category: "ai",
          config_value: { enabled: Boolean(v.mock_mode) },
        },
        {
          config_key: "ai.pipeline_settings",
          category: "ai",
          config_value: {
            fuzzy_match_threshold: Number(v.fuzzy_match_threshold),
            arithmetic_tolerance: 0.01,
            mineru_timeout_seconds: 60,
            vlm_fallback_enabled: Boolean(v.vlm_fallback_enabled),
          },
        },
        {
          config_key: "ai.endpoints",
          category: "ai",
          config_value: {
            mineru_api_url: v.mineru_api_url || "",
            mineru_api_key: v.mineru_api_key || "",
            llm_base_url: v.llm_base_url || "",
            llm_model: v.llm_model || "",
            llm_api_key: v.llm_api_key || "",
            vlm_base_url: v.vlm_base_url || "",
            vlm_model: v.vlm_model || "",
            vlm_api_key: v.vlm_api_key || "",
          },
        },
      ]);
      hydrateConfigForm(updated);
      message.success("风控与大模型配置已保存");
      await loadAuditLogs();
    } catch (err) {
      message.error(extractApiErrorMessage(err, "保存配置失败"));
    } finally {
      setSavingConfigs(false);
    }
  };

  // Demo reset & asset downloads
  const handleDemoReset = async () => {
    setResettingDemo(true);
    try {
      const res = await adminApi.resetDemoData();
      triggerOrdersRefresh();
      message.success(
        `演示数据已重置：恢复 ${res.contracts_count} 份合同、${res.materials_count} 类物料、${res.orders_count} 笔初始订单`
      );
      await Promise.all([loadContracts(), loadMaterials(), loadConfigs(), loadAuditLogs()]);
    } catch (err) {
      message.error(extractApiErrorMessage(err, "重置演示数据失败"));
    } finally {
      setResettingDemo(false);
    }
  };

  const handleDownloadDemoAsset = async (assetName: string) => {
    try {
      const blob = await adminApi.downloadDemoAsset(assetName);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = assetName;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      message.error(extractApiErrorMessage(err, "下载演示素材失败"));
    }
  };

  return (
    <div className="mx-auto max-w-[1520px] space-y-4 p-5">
      <div>
        <h1 className="m-0 text-xl font-semibold text-slate-900">系统治理与主数据配置中心</h1>
        <p className="m-0 mt-0.5 text-xs text-slate-500">
          全量管理商贸合同台账、标准化物料俗称词典、风控与 AI 模型参数、操作审计日志与演示环境
        </p>
      </div>

      <Card className="shadow-sm">
        <Tabs
          items={[
            {
              key: "contracts",
              label: `商贸合同台账 (${contracts.length})`,
              children: (
                <div className="space-y-3">
                  <div className="flex justify-between">
                    <Button
                      type="primary"
                      icon={<PlusOutlined />}
                      onClick={() => openContractModal()}
                    >
                      新增合同
                    </Button>
                    <Button icon={<ReloadOutlined />} onClick={loadContracts}>
                      刷新
                    </Button>
                  </div>
                  <Table<Contract>
                    rowKey="id"
                    size="small"
                    loading={contractsLoading}
                    pagination={false}
                    scroll={{ x: 1180 }}
                    dataSource={contracts}
                    columns={[
                      { title: "合同编号", dataIndex: "contract_no", width: 130 },
                      {
                        title: "类型",
                        dataIndex: "contract_type",
                        width: 80,
                        render: (v: string) => (
                          <Tag color={v === "sales" ? "blue" : "cyan"}>
                            {v === "sales" ? "销售" : "采购"}
                          </Tag>
                        ),
                      },
                      { title: "归属部门", dataIndex: "dept_name", width: 135 },
                      { title: "签约单位", dataIndex: "counterparty", width: 190, ellipsis: true },
                      { title: "工程项目", dataIndex: "project_name", width: 145, ellipsis: true },
                      {
                        title: "合同额度占用",
                        width: 240,
                        render: (_, r) => {
                          const total = Math.max(Number(r.total_amount) || 0, 1);
                          const used = Number(r.used_amount) || 0;
                          const pct = Math.min(100, Math.round((used / total) * 100));
                          return (
                            <div className="space-y-0.5 text-xs">
                              <div className="flex justify-between">
                                <span>已用 {formatCurrency(used)}</span>
                                <span className="text-slate-400">
                                  总额 {formatCurrency(total)}
                                </span>
                              </div>
                              <Progress
                                percent={pct}
                                size="small"
                                status={pct >= 90 ? "exception" : "active"}
                              />
                            </div>
                          );
                        },
                      },
                      {
                        title: "单数（已用/上限）",
                        width: 120,
                        render: (_, r) => `${r.used_order_count} / ${r.max_order_count}`,
                      },
                      {
                        title: "操作",
                        width: 210,
                        fixed: "right",
                        render: (_, r) => (
                          <Space size="small">
                            <Button
                              size="small"
                              icon={<EditOutlined />}
                              onClick={() => openContractModal(r)}
                            >
                              编辑
                            </Button>
                            <Popconfirm
                              title="确认将该合同已用额度与单数清零吗？"
                              onConfirm={() => handleResetContractQuota(r)}
                            >
                              <Button size="small">重置额度</Button>
                            </Popconfirm>
                            <Popconfirm
                              title={`确认删除合同 ${r.contract_no} 吗？`}
                              onConfirm={() => handleDeleteContract(r)}
                            >
                              <Button size="small" danger icon={<DeleteOutlined />} />
                            </Popconfirm>
                          </Space>
                        ),
                      },
                    ]}
                  />
                </div>
              ),
            },
            {
              key: "materials",
              label: `标准化物料编码映射库 (${materials.length})`,
              children: (
                <div className="space-y-3">
                  <div className="flex justify-between">
                    <Button
                      type="primary"
                      icon={<PlusOutlined />}
                      onClick={() => openMaterialModal()}
                    >
                      新增标准物料
                    </Button>
                    <Button icon={<ReloadOutlined />} onClick={loadMaterials}>
                      刷新
                    </Button>
                  </div>
                  <Table<Material>
                    rowKey="id"
                    size="small"
                    loading={materialsLoading}
                    pagination={false}
                    scroll={{ x: 1120 }}
                    dataSource={materials}
                    columns={[
                      { title: "标准编码", dataIndex: "std_code", width: 165 },
                      { title: "标准品名", dataIndex: "std_name", width: 185 },
                      { title: "品牌规格", dataIndex: "spec", width: 130 },
                      { title: "单位", dataIndex: "unit", width: 64 },
                      {
                        title: "公允价",
                        dataIndex: "fair_price",
                        width: 105,
                        render: (v: string) => formatCurrency(v),
                      },
                      {
                        title: "阈值%",
                        dataIndex: "price_tolerance_pct",
                        width: 80,
                        render: (v: string) => `${v}%`,
                      },
                      {
                        title: "俗称别名词典（实时生效）",
                        dataIndex: "aliases",
                        render: (aliases: string[]) => (
                          <div className="flex flex-wrap gap-1">
                            {(aliases || []).map((a) => (
                              <Tag key={a} color="cyan">
                                {a}
                              </Tag>
                            ))}
                          </div>
                        ),
                      },
                      {
                        title: "操作",
                        width: 140,
                        fixed: "right",
                        render: (_, m) => (
                          <Space size="small">
                            <Button
                              size="small"
                              icon={<EditOutlined />}
                              onClick={() => openMaterialModal(m)}
                            >
                              维护别名
                            </Button>
                            <Popconfirm
                              title={`确认删除物料 ${m.std_code} 吗？`}
                              onConfirm={() => handleDeleteMaterial(m)}
                            >
                              <Button size="small" danger icon={<DeleteOutlined />} />
                            </Popconfirm>
                          </Space>
                        ),
                      },
                    ]}
                  />
                </div>
              ),
            },
            {
              key: "configs",
              label: "风控与大模型参数配置",
              children: (
                <Form
                  form={configForm}
                  layout="vertical"
                  className="max-w-4xl space-y-4"
                  disabled={configsLoading}
                >
                  <Card title="风控核验策略参数" size="small">
                    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                      <Form.Item label="公允价偏离预警阈值 (%)" name="default_pct">
                        <InputNumber min={1} max={100} className="w-full" />
                      </Form.Item>
                      <Form.Item label="高危偏离强警告阈值 (%)" name="hard_warning_pct">
                        <InputNumber min={1} max={100} className="w-full" />
                      </Form.Item>
                      <Form.Item label="合同额度预警阈值 (%)" name="warning_threshold_pct">
                        <InputNumber min={1} max={100} className="w-full" />
                      </Form.Item>
                      <Form.Item
                        label="超额提交必须填写特批说明"
                        name="require_reason"
                        valuePropName="checked"
                      >
                        <Switch checkedChildren="强制要求" unCheckedChildren="允许跳过" />
                      </Form.Item>
                    </div>
                  </Card>

                  <Card title="MinerU 与大模型服务接入参数（敏感 Key 已脱敏保护）" size="small">
                    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                      <Form.Item
                        label="离线仿真模式（MOCK_AI_MODE）"
                        name="mock_mode"
                        valuePropName="checked"
                      >
                        <Switch checkedChildren="开启 Mock 仿真" unCheckedChildren="连接真实服务" />
                      </Form.Item>
                      <Form.Item
                        label="异常自动触发 VLM 复核"
                        name="vlm_fallback_enabled"
                        valuePropName="checked"
                      >
                        <Switch checkedChildren="开启" unCheckedChildren="关闭" />
                      </Form.Item>
                      <Form.Item label="物料模糊匹配阈值 (0~1)" name="fuzzy_match_threshold">
                        <InputNumber min={0.1} max={1} step={0.05} className="w-full" />
                      </Form.Item>
                      <Form.Item label="MinerU API 服务地址" name="mineru_api_url">
                        <Input placeholder="https://mineru.net/api/v4" />
                      </Form.Item>
                      <Form.Item label="MinerU API Key" name="mineru_api_key">
                        <Input.Password placeholder="输入新 Key 或保留脱敏掩码" />
                      </Form.Item>
                      <Form.Item label="业务 LLM Endpoint" name="llm_base_url">
                        <Input placeholder="https://api.deepseek.com/v1" />
                      </Form.Item>
                      <Form.Item label="业务 LLM 模型名称" name="llm_model">
                        <Input placeholder="deepseek-chat" />
                      </Form.Item>
                      <Form.Item label="业务 LLM API Key" name="llm_api_key">
                        <Input.Password placeholder="输入新 Key 或保留脱敏掩码" />
                      </Form.Item>
                      <Form.Item label="视觉 VLM 模型名称" name="vlm_model">
                        <Input placeholder="如 qwen-vl-max" />
                      </Form.Item>
                      <Form.Item label="视觉 VLM API Key" name="vlm_api_key">
                        <Input.Password placeholder="输入新 Key 或保留脱敏掩码" />
                      </Form.Item>
                    </div>
                  </Card>

                  <div className="flex justify-end gap-2">
                    <Button icon={<ReloadOutlined />} onClick={loadConfigs}>
                      重新读取
                    </Button>
                    <Button
                      type="primary"
                      icon={<SaveOutlined />}
                      loading={savingConfigs}
                      onClick={handleSaveConfigs}
                    >
                      保存全部配置
                    </Button>
                  </div>
                </Form>
              ),
            },
            {
              key: "audit",
              label: "全量操作审计追溯日志",
              children: (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <Input
                      placeholder="操作人姓名"
                      value={auditOperator}
                      onChange={(e) => {
                        setAuditOperator(e.target.value);
                        setAuditPage(1);
                      }}
                      allowClear
                      style={{ width: 150 }}
                    />
                    <Select
                      value={auditAction}
                      onChange={(v) => {
                        setAuditAction(v);
                        setAuditPage(1);
                      }}
                      style={{ width: 175 }}
                      options={[
                        { value: "", label: "全部动作类型" },
                        ...Object.entries(AUDIT_ACTION_LABELS).map(([k, v]) => ({
                          value: k,
                          label: v,
                        })),
                      ]}
                    />
                    <Select
                      value={auditOverQuota}
                      onChange={(v) => {
                        setAuditOverQuota(v);
                        setAuditPage(1);
                      }}
                      style={{ width: 140 }}
                      options={[
                        { value: "", label: "全部超额状态" },
                        { value: "true", label: "仅超额标记" },
                        { value: "false", label: "仅额度正常" },
                      ]}
                    />
                    <Input
                      placeholder="目标单据号"
                      value={auditOrderNo}
                      onChange={(e) => {
                        setAuditOrderNo(e.target.value);
                        setAuditPage(1);
                      }}
                      allowClear
                      style={{ width: 185 }}
                    />
                    <DatePicker.RangePicker
                      value={auditRange as [dayjs.Dayjs, dayjs.Dayjs] | null}
                      onChange={(dates) => {
                        setAuditRange(dates);
                        setAuditPage(1);
                      }}
                    />
                    <Button type="primary" icon={<SearchOutlined />} onClick={loadAuditLogs}>
                      查询
                    </Button>
                  </div>

                  <Table<AuditLog>
                    rowKey="id"
                    size="small"
                    loading={auditLoading}
                    scroll={{ x: 1220 }}
                    dataSource={auditLogs}
                    pagination={{
                      current: auditPage,
                      pageSize: auditPageSize,
                      total: auditTotal,
                      showTotal: (t) => `共 ${t} 条审计流水`,
                      onChange: (p, ps) => {
                        setAuditPage(p);
                        setAuditPageSize(ps);
                      },
                    }}
                    columns={[
                      {
                        title: "时间",
                        dataIndex: "created_at",
                        width: 165,
                        render: (v: string) => dayjs(v).format("YYYY-MM-DD HH:mm:ss"),
                      },
                      { title: "操作人", dataIndex: "operator_name", width: 125 },
                      { title: "部门", dataIndex: "dept_id", width: 110 },
                      {
                        title: "动作类型",
                        dataIndex: "action",
                        width: 145,
                        render: (v: string) => (
                          <Tag color="blue">{AUDIT_ACTION_LABELS[v] || v}</Tag>
                        ),
                      },
                      {
                        title: "目标单据号",
                        dataIndex: "target_order_no",
                        width: 195,
                        render: (v: string | null) =>
                          v ? <span className="font-mono text-xs">{v}</span> : "-",
                      },
                      {
                        title: "超额标记",
                        dataIndex: "over_quota_flag",
                        width: 95,
                        render: (f: boolean) =>
                          f ? <Tag color="error">超额</Tag> : <Tag color="default">正常</Tag>,
                      },
                      {
                        title: "输入原文",
                        dataIndex: "raw_input_text",
                        width: 240,
                        ellipsis: true,
                        render: (v: string | null) => v || "-",
                      },
                      {
                        title: "文件 SHA-256",
                        dataIndex: "file_sha256",
                        width: 190,
                        ellipsis: true,
                        render: (v: string | null) =>
                          v ? <span className="font-mono text-[11px]">{v}</span> : "-",
                      },
                    ]}
                  />
                </div>
              ),
            },
            {
              key: "demo",
              label: "演示环境快捷面板",
              children: (
                <div className="grid max-w-4xl grid-cols-1 gap-4 md:grid-cols-2">
                  <Card title="一键恢复初始演示环境" size="small">
                    <Alert
                      type="info"
                      showIcon
                      className="mb-4 text-xs"
                      message="多轮现场演示前一键清理新产生的测试单据，恢复 4 份合同原始剩余额度与 6 笔样本订单。"
                    />
                    <Popconfirm
                      title="确认清空新增测试订单并恢复全部模拟数据吗？"
                      onConfirm={handleDemoReset}
                    >
                      <Button
                        type="primary"
                        danger
                        icon={<ReloadOutlined />}
                        loading={resettingDemo}
                      >
                        一键重置模拟数据
                      </Button>
                    </Popconfirm>
                  </Card>

                  <Card title="标准演示素材下载入口" size="small">
                    <div className="space-y-3 text-xs text-slate-600">
                      <div className="flex items-center justify-between rounded border border-slate-200 p-2.5">
                        <div>
                          <div className="font-semibold text-slate-800">
                            demo_delivery_note_cement.png
                          </div>
                          <div>仿真纸质发货签收单（42.5 水泥 500 吨，触发超额特批）</div>
                        </div>
                        <Button
                          size="small"
                          icon={<DownloadOutlined />}
                          onClick={() => handleDownloadDemoAsset("demo_delivery_note_cement.png")}
                        >
                          下载
                        </Button>
                      </div>

                      <div className="flex items-center justify-between rounded border border-slate-200 p-2.5">
                        <div>
                          <div className="font-semibold text-slate-800">
                            demo_batch_orders.xlsx
                          </div>
                          <div>5 行混合批量导入样本（2 行有效 + 3 行异常待修复）</div>
                        </div>
                        <Button
                          size="small"
                          icon={<DownloadOutlined />}
                          onClick={() => handleDownloadDemoAsset("demo_batch_orders.xlsx")}
                        >
                          下载
                        </Button>
                      </div>
                    </div>
                  </Card>
                </div>
              ),
            },
          ]}
        />
      </Card>

      {/* Contract Create / Edit Modal */}
      <Modal
        title={editingContract ? `编辑合同 ${editingContract.contract_no}` : "新增商贸合同"}
        open={contractModalOpen}
        onOk={handleSaveContract}
        onCancel={() => setContractModalOpen(false)}
        width={640}
        destroyOnClose
      >
        <Form form={contractForm} layout="vertical" className="mt-3">
          <div className="grid grid-cols-2 gap-3">
            <Form.Item
              label="合同编号"
              name="contract_no"
              rules={[{ required: true, message: "请输入合同编号" }]}
            >
              <Input disabled={Boolean(editingContract)} placeholder="如 2026-WZ-200" />
            </Form.Item>
            <Form.Item label="合同类型" name="contract_type" rules={[{ required: true }]}>
              <Select
                options={[
                  { value: "sales", label: "销售合同 (sales)" },
                  { value: "purchase", label: "采购合同 (purchase)" },
                ]}
              />
            </Form.Item>
            <Form.Item label="归属部门" name="dept_id" rules={[{ required: true }]}>
              <Select
                options={DEPT_OPTIONS.map((d) => ({ value: d.value, label: d.label }))}
              />
            </Form.Item>
            <Form.Item label="状态" name="status" rules={[{ required: true }]}>
              <Select
                options={[
                  { value: "active", label: "履行中 (active)" },
                  { value: "inactive", label: "已停用 (inactive)" },
                ]}
              />
            </Form.Item>
            <Form.Item
              label="签约单位"
              name="counterparty"
              rules={[{ required: true, message: "请输入签约单位" }]}
            >
              <Input />
            </Form.Item>
            <Form.Item
              label="工程项目"
              name="project_name"
              rules={[{ required: true, message: "请输入工程项目" }]}
            >
              <Input />
            </Form.Item>
            <Form.Item
              label="默认送货地址"
              name="delivery_address"
              rules={[{ required: true, message: "请输入送货地址" }]}
              className="col-span-2"
            >
              <Input />
            </Form.Item>
            <Form.Item label="合同总额(元)" name="total_amount" rules={[{ required: true }]}>
              <InputNumber min={1} className="w-full" />
            </Form.Item>
            <Form.Item label="已用金额(元)" name="used_amount" rules={[{ required: true }]}>
              <InputNumber min={0} className="w-full" />
            </Form.Item>
            <Form.Item label="最大可下单数" name="max_order_count" rules={[{ required: true }]}>
              <InputNumber min={1} className="w-full" />
            </Form.Item>
            <Form.Item label="累计已下单数" name="used_order_count" rules={[{ required: true }]}>
              <InputNumber min={0} className="w-full" />
            </Form.Item>
          </div>
        </Form>
      </Modal>

      {/* Material Create / Edit Modal with Visual Tag Alias Editor */}
      <Modal
        title={editingMaterial ? `维护物料 ${editingMaterial.std_code}` : "新增标准物料"}
        open={materialModalOpen}
        onOk={handleSaveMaterial}
        onCancel={() => setMaterialModalOpen(false)}
        width={620}
        destroyOnClose
      >
        <Form form={materialForm} layout="vertical" className="mt-3">
          <div className="grid grid-cols-2 gap-3">
            <Form.Item
              label="标准物料编码"
              name="std_code"
              rules={[{ required: true, message: "请输入标准编码" }]}
            >
              <Input disabled={Boolean(editingMaterial)} placeholder="如 STL-RB-400E-25" />
            </Form.Item>
            <Form.Item
              label="标准品名"
              name="std_name"
              rules={[{ required: true, message: "请输入标准品名" }]}
            >
              <Input />
            </Form.Item>
            <Form.Item
              label="品牌规格"
              name="spec"
              rules={[{ required: true, message: "请输入品牌规格" }]}
            >
              <Input />
            </Form.Item>
            <Form.Item label="计量单位" name="unit" rules={[{ required: true }]}>
              <Input />
            </Form.Item>
            <Form.Item label="公允基准价(元)" name="fair_price" rules={[{ required: true }]}>
              <InputNumber min={0.01} className="w-full" />
            </Form.Item>
            <Form.Item label="偏离预警阈值(%)" name="price_tolerance_pct" rules={[{ required: true }]}>
              <InputNumber min={1} max={100} className="w-full" />
            </Form.Item>
          </div>

          <div className="mt-2 rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-2">
            <div className="text-xs font-medium text-slate-700">
              俗称别名词典（修改保存后物料纠错引擎立即生效）
            </div>
            <div className="flex flex-wrap gap-1.5">
              {aliasList.map((a) => (
                <Tag
                  key={a}
                  color="cyan"
                  closable
                  onClose={() => setAliasList((prev) => prev.filter((item) => item !== a))}
                >
                  {a}
                </Tag>
              ))}
              {aliasList.length === 0 && (
                <span className="text-xs text-slate-400">暂无别名，请在下方添加</span>
              )}
            </div>
            <div className="flex gap-2">
              <Input
                size="small"
                placeholder="输入新俗称别名，如：特供抗震钢20号"
                value={aliasInput}
                onChange={(e) => setAliasInput(e.target.value)}
                onPressEnter={(e) => {
                  e.preventDefault();
                  handleAddAlias();
                }}
              />
              <Button size="small" type="primary" onClick={handleAddAlias}>
                添加别名
              </Button>
            </div>
          </div>
        </Form>
      </Modal>
    </div>
  );
}
