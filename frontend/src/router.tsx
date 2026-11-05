import { createBrowserRouter } from "react-router-dom";
import { Layout } from "./components/Layout";
import { Placeholder } from "./pages/Placeholder";
import { DevMswTest } from "./pages/DevMswTest";

// TODO: страницы из pages/client и pages/backoffice, RequireRole (auth/)
export const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: "/", element: <Placeholder title="Home" /> },
      { path: "/login", element: <Placeholder title="Login" /> },
      { path: "/transfer", element: <Placeholder title="Transfer" /> },
      { path: "/backoffice", element: <Placeholder title="Backoffice" /> },
      { path: "/dev/msw", element: <DevMswTest /> },
    ],
  },
]);
