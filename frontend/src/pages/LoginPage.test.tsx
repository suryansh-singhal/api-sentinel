import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { ToastProvider } from "../context/ToastContext";
import LoginPage from "./LoginPage";

vi.mock("../services/api", () => ({
  authApi: { login: vi.fn(), register: vi.fn() },
  userApi: { me: vi.fn() },
}));

import { authApi, userApi } from "../services/api";

const user = {
  id: 1,
  email: "a@example.com",
  full_name: null,
  is_active: true,
  alert_email: null,
  email_alerts_enabled: true,
  created_at: "2026-01-01T00:00:00Z",
};

function renderLogin() {
  return render(
    <ToastProvider>
      <MemoryRouter initialEntries={["/login"]}>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/" element={<div>Home page</div>} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    </ToastProvider>,
  );
}

describe("LoginPage", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
  });

  it("submits credentials, stores the token and redirects", async () => {
    vi.mocked(authApi.login).mockResolvedValue({ access_token: "tok123", token_type: "bearer", expires_in: 3600, user });
    vi.mocked(userApi.me).mockResolvedValue(user);
    renderLogin();

    await userEvent.type(screen.getByLabelText("Email"), "a@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Passw0rd!");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(authApi.login).toHaveBeenCalledWith("a@example.com", "Passw0rd!");
    expect(await screen.findByText("Home page")).toBeInTheDocument();
    expect(localStorage.getItem("sentinel_token")).toBe("tok123");
  });

  it("shows an error when login fails", async () => {
    vi.mocked(authApi.login).mockRejectedValue(new Error("Invalid email or password"));
    renderLogin();

    await userEvent.type(screen.getByLabelText("Email"), "a@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Invalid email or password"));
    expect(localStorage.getItem("sentinel_token")).toBeNull();
  });

  it("disables submit until both fields are filled", () => {
    renderLogin();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeDisabled();
  });
});
