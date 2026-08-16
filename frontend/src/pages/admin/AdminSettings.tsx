import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Badge, Button, Group, Modal, Paper, Select, Stack, Switch, Table, Tabs,
  Text, TextInput,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { STATUS_COLORS } from "../../theme";

const KINDS = ["cause_category", "observation_category", "injury_type", "waste_type", "env_parameter"];

export default function AdminSettings() {
  const qc = useQueryClient();
  const err = (e: unknown) => notifications.show({ message: (e as Error).message, color: "red" });
  const [kind, setKind] = useState<string>(KINDS[0]);
  const [lookupModal, setLookupModal] = useState(false);
  const [lf, setLf] = useState({ code: "", label: "" });

  const { data: lookups } = useQuery({
    queryKey: ["lookups", kind],
    queryFn: () => api<any[]>(`/api/v1/hse/lookup-values?kind=${kind}`),
  });
  const { data: rules } = useQuery({
    queryKey: ["notification-rules"],
    queryFn: () => api<any[]>("/api/v1/hse/notification-rules"),
  });
  const { data: matrix } = useQuery({
    queryKey: ["risk-matrix"],
    queryFn: () => api<any>("/api/v1/hse/risk-matrix"),
  });

  const addLookup = useMutation({
    mutationFn: () => api("/api/v1/hse/lookup-values", { method: "POST", json: { kind, ...lf } }),
    onSuccess: () => { setLookupModal(false); setLf({ code: "", label: "" }); qc.invalidateQueries({ queryKey: ["lookups", kind] }); },
    onError: err,
  });
  const toggleRule = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      api(`/api/v1/hse/notification-rules/${id}`, { method: "PATCH", json: { is_enabled: enabled } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notification-rules"] }),
    onError: err,
  });
  const sweep = useMutation({
    mutationFn: () => api<{ fired: Record<string, number> }>("/api/v1/hse/notifications/sweep", { method: "POST" }),
    onSuccess: (r) => {
      const fired = Object.entries(r.fired).filter(([, v]) => v > 0);
      notifications.show({
        title: "Sweep complete",
        message: fired.length ? fired.map(([k, v]) => `${k}: ${v}`).join(", ") : "Nothing due",
        color: "teal",
      });
    },
    onError: err,
  });

  return (
    <Tabs defaultValue="lookups">
      <Tabs.List mb="md">
        <Tabs.Tab value="lookups">Lookups</Tabs.Tab>
        <Tabs.Tab value="rules">Notification rules</Tabs.Tab>
        <Tabs.Tab value="matrix">Risk matrix</Tabs.Tab>
      </Tabs.List>

      <Tabs.Panel value="lookups">
        <Paper p="md">
          <Group mb="sm" justify="space-between">
            <Select data={KINDS} value={kind} onChange={(v) => v && setKind(v)} allowDeselect={false} w={220} />
            <Button size="sm" onClick={() => setLookupModal(true)}>+ Add value</Button>
          </Group>
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Code</Table.Th>
                <Table.Th>Label</Table.Th>
                <Table.Th>Active</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {(lookups ?? []).map((l) => (
                <Table.Tr key={l.id}>
                  <Table.Td>{l.code}</Table.Td>
                  <Table.Td>{l.label}</Table.Td>
                  <Table.Td>{l.is_active ? "✓" : "—"}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Paper>
      </Tabs.Panel>

      <Tabs.Panel value="rules">
        <Paper p="md">
          <Group justify="flex-end" mb="sm">
            <Button size="sm" variant="light" loading={sweep.isPending} onClick={() => sweep.mutate()}>
              Run sweep now
            </Button>
          </Group>
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Rule</Table.Th>
                <Table.Th>Days before</Table.Th>
                <Table.Th>Notify roles</Table.Th>
                <Table.Th>Enabled</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {(rules ?? []).map((r) => (
                <Table.Tr key={r.id}>
                  <Table.Td>{r.rule_type.replace(/_/g, " ")}</Table.Td>
                  <Table.Td>{r.days_before}</Table.Td>
                  <Table.Td><Text size="xs">{r.notify_roles}</Text></Table.Td>
                  <Table.Td>
                    <Switch
                      checked={r.is_enabled}
                      onChange={(e) => toggleRule.mutate({ id: r.id, enabled: e.currentTarget.checked })}
                    />
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Paper>
      </Tabs.Panel>

      <Tabs.Panel value="matrix">
        <Paper p="md">
          <Text fw={600} mb="xs">5×5 Risk Matrix (likelihood ↓ × severity →)</Text>
          {matrix && (
            <div className="table-scroll">
              <Table withColumnBorders w="auto">
                <Table.Tbody>
                  {[...matrix.cells].reverse().map((row: any[], i: number) => (
                    <Table.Tr key={i}>
                      {row.map((cell: any) => (
                        <Table.Td key={cell.severity} p={4}>
                          <Badge
                            fullWidth
                            color={STATUS_COLORS[cell.level_name ?? ""] ?? "gray"}
                            variant="filled"
                            radius="sm"
                          >
                            {cell.likelihood}×{cell.severity}
                          </Badge>
                        </Table.Td>
                      ))}
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </div>
          )}
          <Group mt="sm" gap="xs">
            {matrix?.levels.map((l: any) => (
              <Badge key={l.id} color={STATUS_COLORS[l.name] ?? "gray"} variant="light">
                {l.name} ({l.min_score}–{l.max_score}){l.requires_approval ? " · approval required" : ""}
              </Badge>
            ))}
          </Group>
        </Paper>
      </Tabs.Panel>

      <Modal opened={lookupModal} onClose={() => setLookupModal(false)} title={`Add ${kind.replace(/_/g, " ")}`}>
        <Stack gap="sm">
          <TextInput label="Code" required value={lf.code} onChange={(e) => setLf({ ...lf, code: e.currentTarget.value })} />
          <TextInput label="Label" required value={lf.label} onChange={(e) => setLf({ ...lf, label: e.currentTarget.value })} />
          <Button disabled={!lf.code || !lf.label} onClick={() => addLookup.mutate()}>Add</Button>
        </Stack>
      </Modal>
    </Tabs>
  );
}
