/**
 * Entry point: the browser loads index.html, which loads this module.
 *
 * It mounts the React tree into <div id="root"> with two providers around
 * the pages: TanStack Query (server data shared by all components) and React
 * Router (which page matches the current address).
 */

import "./styles/global.css";

import { QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter } from "react-router";
import { RouterProvider } from "react-router/dom";

import { createQueryClient } from "@/lib/queryClient";
import { routes } from "@/router";

const queryClient = createQueryClient();
const router = createBrowserRouter(routes);

const container = document.getElementById("root");
if (!container) throw new Error('index.html must contain <div id="root">');

createRoot(container).render(
  // StrictMode runs extra checks in development (e.g. renders twice to reveal
  // side effects done during rendering). It does nothing in production.
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);
