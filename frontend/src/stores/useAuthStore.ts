import { create } from "zustand";
import { TOKEN_STORAGE_KEY, USER_STORAGE_KEY } from "../api/client";
import { authApi } from "../api/endpoints";
import type { UserInfo } from "../types";
import { useAssistantStore } from "./useAssistantStore";

interface AuthState {
  token: string | null;
  user: UserInfo | null;
  isLoading: boolean;
  login: (username: string, password: string) => Promise<UserInfo>;
  fetchMe: () => Promise<void>;
  logout: () => void;
}

function loadStoredUser(): UserInfo | null {
  try {
    const raw = localStorage.getItem(USER_STORAGE_KEY);
    return raw ? (JSON.parse(raw) as UserInfo) : null;
  } catch {
    return null;
  }
}

export const useAuthStore = create<AuthState>((set) => ({
  token: localStorage.getItem(TOKEN_STORAGE_KEY),
  user: loadStoredUser(),
  isLoading: false,

  async login(username: string, password: string) {
    set({ isLoading: true });
    try {
      const data = await authApi.login(username, password);
      localStorage.setItem(TOKEN_STORAGE_KEY, data.access_token);
      localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(data.user));
      useAssistantStore.getState().reset();
      set({ token: data.access_token, user: data.user, isLoading: false });
      return data.user;
    } catch (err) {
      set({ isLoading: false });
      throw err;
    }
  },

  async fetchMe() {
    const token = localStorage.getItem(TOKEN_STORAGE_KEY);
    if (!token) return;
    try {
      const user = await authApi.me();
      localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user));
      set({ user, token });
    } catch {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
      localStorage.removeItem(USER_STORAGE_KEY);
      set({ user: null, token: null });
    }
  },

  logout() {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    localStorage.removeItem(USER_STORAGE_KEY);
    useAssistantStore.getState().reset();
    set({ token: null, user: null });
  },
}));
