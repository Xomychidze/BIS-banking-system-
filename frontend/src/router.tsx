import { createBrowserRouter } from "react-router-dom";
import { Layout } from "./components/Layout";
import { Placeholder } from "./pages/Placeholder";
import { DevMswTest } from "./pages/DevMswTest";
import { BackofficeLayout } from "./pages/backoffice/BackofficeLayout";
import { KycQueuePage } from "./pages/backoffice/KycQueuePage";

// TODO: страницы из pages/client и pages/backoffice, RequireRole (auth/)
export const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: "/", element: <Placeholder title="Home" /> },
      { path: "/login", element: <Placeholder title="Login" /> },
      { path: "/transfer", element: <Placeholder title="Transfer" /> },
      {
        path: "/backoffice",
        element: <BackofficeLayout />,
        children: [
          { index: true, element: <KycQueuePage /> },
          { path: "clients", element: <Placeholder title="Клиенты" /> },
          { path: "audit", element: <Placeholder title="Аудит" /> },
          { path: "clock", element: <Placeholder title="Демо-часы" /> },
        ],
      },
      { path: "/dev/msw", element: <DevMswTest /> },
    ],
  },
]);
