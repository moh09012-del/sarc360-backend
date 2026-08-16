/** Record page scaffolding: header with ref/status/actions + sections. */
import type { ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { Anchor, Breadcrumbs, Group, Paper, Stack, Text, Title } from "@mantine/core";
import { StatusChip } from "./StatusChip";

interface RecordShellProps {
  refLabel: string;
  title: string;
  status?: string;
  backTo: string;
  backLabel: string;
  actions?: ReactNode;
  children: ReactNode;
}

export function RecordShell({ refLabel, title, status, backTo, backLabel, actions, children }: RecordShellProps) {
  const navigate = useNavigate();
  return (
    <Stack gap="md">
      <Breadcrumbs>
        <Anchor onClick={() => navigate(backTo)} size="sm">
          {backLabel}
        </Anchor>
        <Text size="sm">{refLabel}</Text>
      </Breadcrumbs>
      <Group justify="space-between" wrap="wrap">
        <Group gap="sm">
          <Title order={3}>{refLabel}</Title>
          {status && <StatusChip value={status} />}
        </Group>
        <Group gap="xs">{actions}</Group>
      </Group>
      <Text fw={500} fz="lg" mt={-8}>
        {title}
      </Text>
      {children}
    </Stack>
  );
}

export function Section({ title, children, actions }: { title: string; children: ReactNode; actions?: ReactNode }) {
  return (
    <Paper p="md">
      <Group justify="space-between" mb="xs">
        <Text fw={600}>{title}</Text>
        {actions}
      </Group>
      {children}
    </Paper>
  );
}

export function Field({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div>
      <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
        {label}
      </Text>
      <Text size="sm">{value ?? "—"}</Text>
    </div>
  );
}
