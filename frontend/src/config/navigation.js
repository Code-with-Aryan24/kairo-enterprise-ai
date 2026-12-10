
import {
  LayoutDashboard,
  MessageSquare,
  Brain,
  FileText,
  BarChart3,
} from "lucide-react";

export const navigationItems = [
  {
    label: "Dashboard",
    path: "/",
    icon: LayoutDashboard,
    description: "Workspace overview",
  },
  {
    label: "Chat",
    path: "/chat",
    icon: MessageSquare,
    description: "AI-powered conversations",
  },
  {
    label: "Knowledge",
    path: "/knowledge",
    icon: Brain,
    description: "Explore indexed knowledge",
  },
  {
    label: "Documents",
    path: "/documents",
    icon: FileText,
    description: "Manage knowledge documents",
  },
  {
    label: "Analytics",
    path: "/analytics",
    icon: BarChart3,
    description: "Workspace insights",
  },
];
