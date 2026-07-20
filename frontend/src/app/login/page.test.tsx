import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import {
  createPublicEnvironment,
  PUBLIC_DEMO_WARNING,
} from "@/config/environment";
import LoginPage, { LoginEnvironmentNotices } from "./page";

const login = vi.fn().mockResolvedValue(undefined);
const replace = vi.fn();
vi.mock("@/components/auth-provider", () => ({
  useAuth: () => ({ accessToken: null, initializing: false, login }),
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));

test("submits local credentials and enters the protected shell", async () => {
  render(<LoginPage />);
  fireEvent.change(screen.getByLabelText("Email address"), {
    target: { value: "admin@incidentloom.local" },
  });
  fireEvent.change(screen.getByLabelText("Password"), {
    target: { value: "ChangeMe123!" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

  await waitFor(() =>
    expect(login).toHaveBeenCalledWith(
      "admin@incidentloom.local",
      "ChangeMe123!",
    ),
  );
  expect(replace).toHaveBeenCalledWith("/");
});

test("shows the synthetic warning in demo without exposing credentials by default", () => {
  render(
    <LoginEnvironmentNotices
      environment={createPublicEnvironment({ appEnv: "demo" })}
    />,
  );
  expect(screen.getByText(PUBLIC_DEMO_WARNING)).toBeInTheDocument();
  expect(
    screen.queryByText(/admin@incidentloom\.local/),
  ).not.toBeInTheDocument();
  expect(screen.queryByText(/demo@incidentloom\.app/)).not.toBeInTheDocument();
});

test("production renders no local or demo account guidance", () => {
  const { container } = render(
    <LoginEnvironmentNotices
      environment={createPublicEnvironment({
        appEnv: "production",
        showDemoEmail: "true",
        showDemoNotice: "true",
      })}
    />,
  );
  expect(container).toBeEmptyDOMElement();
});
