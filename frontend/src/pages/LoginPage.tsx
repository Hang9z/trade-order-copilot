import { LockOutlined, UserOutlined } from "@ant-design/icons";
import { Button, Card, Form, Input, Tag, Typography } from "antd";
import { useNavigate } from "react-router-dom";
import { extractApiErrorMessage } from "../api/client";
import { useAuthStore } from "../stores/useAuthStore";
import { notify as message } from "../utils/notify";

interface DemoAccount {
  username: string;
  password: string;
  roleLabel: string;
  roleColor: string;
  deptName: string;
  desc: string;
}

const DEMO_ACCOUNTS: DemoAccount[] = [
  {
    username: "op_east",
    password: "Demo@2026",
    roleLabel: "业务经办人",
    roleColor: "blue",
    deptName: "华东物资经营部",
    desc: "发起对话/OCR/批量提单、管理华东合同订单",
  },
  {
    username: "op_south",
    password: "Demo@2026",
    roleLabel: "业务经办人",
    roleColor: "cyan",
    deptName: "华南物资经营部",
    desc: "验证部门隔离（仅可见 2026-CG-088 等华南数据）",
  },
  {
    username: "approver_east",
    password: "Demo@2026",
    roleLabel: "业务审批人",
    roleColor: "purple",
    deptName: "华东物资经营部",
    desc: "审核华东待审批/待特批订单（通过/退回/驳回）",
  },
  {
    username: "admin",
    password: "Admin@2026",
    roleLabel: "系统管理员",
    roleColor: "gold",
    deptName: "集团信息中心",
    desc: "全局跨部门查看、维护主数据与系统风控配置",
  },
];

export function LoginPage() {
  const [form] = Form.useForm<{ username: string; password: string }>();
  const navigate = useNavigate();
  const { login, isLoading } = useAuthStore();

  const handleFinish = async (values: { username: string; password: string }) => {
    try {
      const user = await login(values.username.trim(), values.password);
      message.success(`欢迎回来，${user.full_name}`);
      navigate("/");
    } catch (err) {
      message.error(extractApiErrorMessage(err, "登录失败，请检查账号或密码"));
    }
  };

  const handleFillAccount = (acc: DemoAccount) => {
    form.setFieldsValue({ username: acc.username, password: acc.password });
    message.info(`已填充演示账号：${acc.username}（${acc.deptName}）`);
  };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-gradient-to-br from-slate-100 via-blue-50/40 to-slate-100 px-4 py-8">
      <div className="w-full max-w-3xl space-y-6">
        <div className="text-center">
          <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl bg-blue-600 text-xl font-bold text-white shadow-md">
            智
          </div>
          <Typography.Title level={3} className="!mb-1">
            智能商贸提单助手
          </Typography.Title>
          <Typography.Text type="secondary">
            大宗物资供应链三模态智能提单与风控履约系统
          </Typography.Text>
        </div>

        <Card className="mx-auto max-w-md shadow-sm">
          <Form
            form={form}
            layout="vertical"
            onFinish={handleFinish}
            initialValues={{ username: "op_east", password: "" }}
          >
            <Form.Item
              label="登录账号"
              name="username"
              rules={[{ required: true, message: "请输入登录账号" }]}
            >
              <Input
                prefix={<UserOutlined className="text-slate-400" />}
                placeholder="请输入账号，如 op_east"
                size="large"
              />
            </Form.Item>

            <Form.Item
              label="登录密码"
              name="password"
              rules={[{ required: true, message: "请输入登录密码" }]}
            >
              <Input.Password
                prefix={<LockOutlined className="text-slate-400" />}
                placeholder="请输入密码"
                size="large"
              />
            </Form.Item>

            <Button
              type="primary"
              htmlType="submit"
              size="large"
              block
              loading={isLoading}
            >
              登录系统
            </Button>
          </Form>
        </Card>

        <Card
          title="演示账号一键填充"
          size="small"
          className="shadow-sm"
          extra={<span className="text-xs text-slate-400">点击任意卡片快速填入账号密码</span>}
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {DEMO_ACCOUNTS.map((acc) => (
              <button
                key={acc.username}
                type="button"
                data-testid={`demo-account-${acc.username}`}
                onClick={() => handleFillAccount(acc)}
                className="cursor-pointer rounded-lg border border-slate-200 bg-slate-50/70 p-3 text-left transition hover:border-blue-400 hover:bg-blue-50/60"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-sm font-semibold text-slate-900">
                    {acc.username}
                  </span>
                  <div className="flex items-center gap-1">
                    <Tag color={acc.roleColor} className="mr-0">
                      {acc.roleLabel}
                    </Tag>
                    <Tag className="mr-0">{acc.deptName}</Tag>
                  </div>
                </div>
                <div className="mt-1.5 text-xs text-slate-500">{acc.desc}</div>
              </button>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
