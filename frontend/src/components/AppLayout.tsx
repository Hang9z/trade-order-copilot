import {
  AppstoreOutlined,
  CloudUploadOutlined,
  LogoutOutlined,
  RobotOutlined,
  SettingOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { Button, Layout, Menu, Tag } from "antd";
import { useEffect } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAssistantStore } from "../stores/useAssistantStore";
import { useAuthStore } from "../stores/useAuthStore";
import { FloatingWidget } from "./FloatingWidget";
import { ROLE_LABELS } from "./StatusBadges";

const { Header, Content } = Layout;

export function AppLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { user, logout } = useAuthStore();
  const { mode, setMode } = useAssistantStore();

  useEffect(() => {
    if (location.pathname === "/workbench") {
      if (mode !== "fullscreen") {
        setMode("fullscreen");
      }
    } else if (mode === "fullscreen") {
      setMode("floating-closed");
    }
  }, [location.pathname, mode, setMode]);

  const menuItems = [
    { key: "/", icon: <AppstoreOutlined />, label: "商贸订单中心" },
    { key: "/workbench", icon: <RobotOutlined />, label: "全屏提单工作台" },
    { key: "/batch-import", icon: <CloudUploadOutlined />, label: "批量导入中心" },
  ];
  if (user?.role === "admin") {
    menuItems.push({ key: "/admin", icon: <SettingOutlined />, label: "系统配置" });
  }

  const handleMenuClick = ({ key }: { key: string }) => {
    if (key === "/workbench") {
      setMode("fullscreen");
    } else if (mode === "fullscreen") {
      setMode("floating-closed");
    }
    navigate(key);
  };

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  return (
    <Layout className="min-h-screen bg-slate-50">
      <Header className="sticky top-0 z-40 flex h-14 items-center justify-between gap-4 border-b border-slate-200 bg-white px-5 shadow-sm">
        <div className="flex min-w-0 flex-1 items-center gap-6">
          <div
            className="flex shrink-0 cursor-pointer items-center gap-2 whitespace-nowrap"
            onClick={() => handleMenuClick({ key: "/" })}
          >
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-600 font-bold text-white">
              智
            </div>
            <span className="text-base font-semibold text-slate-900">
              智能商贸提单助手
            </span>
          </div>
          <Menu
            mode="horizontal"
            selectedKeys={[location.pathname]}
            items={menuItems}
            onClick={handleMenuClick}
            className="min-w-0 flex-1 border-b-0"
          />
        </div>

        <div className="flex shrink-0 items-center gap-3 whitespace-nowrap">
          {user && (
            <div className="flex items-center gap-2 text-xs text-slate-600">
              <UserOutlined className="text-blue-600" />
              <span className="font-medium text-slate-800">{user.full_name}</span>
              <Tag color="blue" className="mr-0">
                {ROLE_LABELS[user.role] || user.role}
              </Tag>
              <Tag color="geekblue" className="mr-0">
                {user.dept_name}
              </Tag>
            </div>
          )}
          <Button
            size="small"
            icon={<LogoutOutlined />}
            onClick={handleLogout}
          >
            退出登录
          </Button>
        </div>
      </Header>

      <Content className="flex-1">
        <Outlet />
      </Content>

      <FloatingWidget />
    </Layout>
  );
}
