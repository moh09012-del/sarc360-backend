/**
 * PHEHSE 360 — application shell: grouped RBAC-pruned sidebar, header with
 * global search, quick-create menu, notification bell, user menu.
 */
import { useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  ActionIcon, AppShell, Badge, Burger, Button, Group, Indicator, Menu, NavLink,
  ScrollArea, Text, TextInput, Title, Tooltip, UnstyledButton,
} from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { api } from "../api/client";
import { useAuth } from "../api/auth";

interface NavItem {
  label: string;
  to: string;
  roles?: string[]; // undefined = any authenticated user
}
interface NavGroup {
  label: string;
  items: NavItem[];
}

const HSE_STAFF = ["hse_manager", "hse_engineer", "hse_supervisor", "environmental_manager",
  "executive", "viewer", "general_manager", "auditor"];

const NAV: NavGroup[] = [
  {
    label: "Overview",
    items: [
      { label: "Dashboard", to: "/" },
      { label: "My Actions", to: "/actions/my" },
      { label: "Management Review", to: "/management-reviews", roles: ["hse_manager", "executive", "general_manager"] },
    ],
  },
  {
    label: "Operations",
    items: [
      { label: "Permits to Work", to: "/permits" },
      { label: "Incidents", to: "/incidents" },
      { label: "Observations", to: "/observations" },
      { label: "Inspections", to: "/inspections" },
      { label: "Actions (CAPA)", to: "/actions" },
    ],
  },
  {
    label: "Risk & Planning",
    items: [
      { label: "Risk Register", to: "/risks", roles: HSE_STAFF },
      { label: "JSA", to: "/jsas", roles: HSE_STAFF },
      { label: "Audits", to: "/audits", roles: HSE_STAFF },
      { label: "Compliance", to: "/compliance", roles: HSE_STAFF },
      { label: "Emergency", to: "/emergency", roles: HSE_STAFF },
      { label: "Environment", to: "/environment", roles: HSE_STAFF },
    ],
  },
  {
    label: "Workforce",
    items: [
      { label: "People", to: "/persons" },
      { label: "Training", to: "/training" },
      { label: "Training Matrix", to: "/training/matrix", roles: [...HSE_STAFF, "hr_manager"] },
      { label: "PPE", to: "/ppe" },
      { label: "Contractors", to: "/contractors", roles: HSE_STAFF },
    ],
  },
  {
    label: "Master Data",
    items: [
      { label: "Sites & Locations", to: "/sites", roles: HSE_STAFF },
      { label: "Activities", to: "/activities", roles: HSE_STAFF },
      { label: "Assets", to: "/assets", roles: HSE_STAFF },
      { label: "Documents", to: "/documents" },
    ],
  },
  {
    label: "Administration",
    items: [
      { label: "HSE Settings", to: "/admin/settings", roles: ["hse_manager"] },
      { label: "KPI Definitions", to: "/admin/kpis", roles: ["hse_manager"] },
      { label: "Employees (HR)", to: "/employees", roles: ["hr_manager", "finance_hr", "hse_manager"] },
    ],
  },
];

const QUICK_CREATE = [
  { label: "Observation", to: "/observations/new" },
  { label: "Incident", to: "/incidents/new" },
  { label: "Permit", to: "/permits/new" },
  { label: "Action", to: "/actions/new" },
];

export default function Shell() {
  const [opened, { toggle, close }] = useDisclosure();
  const { user, logout, hasRole } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [q, setQ] = useState("");

  const { data: unread } = useQuery({
    queryKey: ["unread-count"],
    queryFn: () => api<{ count: number }>("/api/v1/hse/notifications/unread-count"),
    refetchInterval: 60_000,
  });

  const visible = (item: NavItem) => !item.roles || hasRole(...item.roles);

  return (
    <AppShell
      header={{ height: 56 }}
      navbar={{ width: 240, breakpoint: "sm", collapsed: { mobile: !opened } }}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group gap="sm" wrap="nowrap">
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" />
            <UnstyledButton onClick={() => navigate("/")}>
              <Group gap={6} wrap="nowrap">
                <Title order={4} c="brand.7" style={{ whiteSpace: "nowrap" }}>
                  PHEHSE 360
                </Title>
                <Badge size="xs" variant="light" visibleFrom="md">
                  HSE ERP
                </Badge>
              </Group>
            </UnstyledButton>
          </Group>

          <TextInput
            placeholder="Search people, permits, incidents…  "
            value={q}
            onChange={(e) => setQ(e.currentTarget.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && q.trim().length >= 2) {
                navigate(`/search?q=${encodeURIComponent(q.trim())}`);
                setQ("");
              }
            }}
            w={{ base: 150, sm: 320 }}
            size="sm"
            visibleFrom="xs"
          />

          <Group gap="xs" wrap="nowrap">
            <Menu shadow="md" width={180}>
              <Menu.Target>
                <Button size="sm" variant="filled">
                  + Create
                </Button>
              </Menu.Target>
              <Menu.Dropdown>
                {QUICK_CREATE.map((qc) => (
                  <Menu.Item key={qc.to} onClick={() => navigate(qc.to)}>
                    {qc.label}
                  </Menu.Item>
                ))}
              </Menu.Dropdown>
            </Menu>

            <Tooltip label="Notifications">
              <Indicator
                label={unread?.count || undefined}
                size={16}
                disabled={!unread?.count}
                color="red"
              >
                <ActionIcon variant="subtle" size="lg" onClick={() => navigate("/notifications")}>
                  🔔
                </ActionIcon>
              </Indicator>
            </Tooltip>

            <Menu shadow="md" width={200}>
              <Menu.Target>
                <ActionIcon variant="light" size="lg" radius="xl">
                  {(user?.fullName || user?.email || "U").slice(0, 1).toUpperCase()}
                </ActionIcon>
              </Menu.Target>
              <Menu.Dropdown>
                <Menu.Label>
                  {user?.fullName || user?.email}
                  <Text size="xs" c="dimmed">
                    {user?.roles.join(", ")}
                  </Text>
                </Menu.Label>
                <Menu.Divider />
                <Menu.Item onClick={logout}>Sign out</Menu.Item>
              </Menu.Dropdown>
            </Menu>
          </Group>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="xs">
        <ScrollArea>
          {NAV.map((group) => {
            const items = group.items.filter(visible);
            if (!items.length) return null;
            return (
              <div key={group.label}>
                <Text size="xs" fw={700} c="dimmed" tt="uppercase" px="sm" pt="sm" pb={4}>
                  {group.label}
                </Text>
                {items.map((item) => (
                  <NavLink
                    key={item.to}
                    component={Link}
                    to={item.to}
                    label={item.label}
                    active={
                      item.to === "/"
                        ? location.pathname === "/"
                        : location.pathname.startsWith(item.to)
                    }
                    onClick={close}
                    style={{ borderRadius: 8 }}
                  />
                ))}
              </div>
            );
          })}
        </ScrollArea>
      </AppShell.Navbar>

      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
