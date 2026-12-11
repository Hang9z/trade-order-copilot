import { App, message as staticMessage } from "antd";
import type { MessageInstance } from "antd/es/message/interface";
import { useEffect } from "react";

let appMessage: MessageInstance | null = null;

export function NotifyBridge() {
  const { message } = App.useApp();
  useEffect(() => {
    appMessage = message;
    return () => {
      appMessage = null;
    };
  }, [message]);
  return null;
}

export const notify = {
  success: (content: string) => (appMessage ?? staticMessage).success(content),
  error: (content: string) => (appMessage ?? staticMessage).error(content),
  warning: (content: string) => (appMessage ?? staticMessage).warning(content),
  info: (content: string) => (appMessage ?? staticMessage).info(content),
};
