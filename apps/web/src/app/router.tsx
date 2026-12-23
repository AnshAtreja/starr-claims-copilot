import type { RouteObject } from "react-router";
import { NotFound } from "@/components/NotFound";
import { ClaimPage } from "@/features/claim/components/ClaimPage";
import { MetricsPage } from "@/features/metrics/components/MetricsPage";
import { QueuePage } from "@/features/queue/components/QueuePage";
import { NewClaimPage } from "@/features/upload/components/NewClaimPage";
import { AppShell } from "./AppShell";
import { Broken } from "./Broken";

export const routes: RouteObject[] = [
  {
    element: <AppShell />,
    errorElement: <Broken />,
    children: [
      { path: "/", element: <QueuePage /> },
      { path: "/claims/new", element: <NewClaimPage /> },
      { path: "/claims/:claimId", element: <ClaimPage /> },
      { path: "/metrics", element: <MetricsPage /> },
      { path: "*", element: <NotFound what="page" /> },
    ],
  },
];
