/** Job Safety Analyses — list, create, and a modal detail with a draft steps editor. */
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Button, Center, Group, Loader, Modal, Select, Table, Text, TextInput,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { ActivitySelect, SiteSelect, useOptions } from "../../components/selects";

interface JSARow {
  id: string;
  jsa_number: string;
  title: string;
  activity_id: string | null;
  status: string;
  review_date: string | null;
}

interface StepRow {
  task_description: string;
  hazards: string;
  controls: string;
}

const STATUSES = ["draft", "pending_approval", "approved", "expired", "archived"];

export default function JSAs() {
  const qc = useQueryClient();
  const [status, setStatus] = useState<string | null>(null);
  const [newModal, setNewModal] = useState(false);
  const [f, setF] = useState({ title: "", activity_id: null as string | null, site_id: null as string | null });
  const [openId, setOpenId] = useState<string | null>(null);
  const [rows, setRows] = useState<StepRow[]>([]);

  const { data: actOpts } = useOptions("/api/v1/hse/activities");
  const actName = (aid: string | null) => actOpts?.find((o) => o.value === aid)?.label ?? "—";

  const { data: jsa, isLoading: jsaLoading, error: jsaError } = useQuery({
    queryKey: ["jsa", openId],
    queryFn: () => api<any>(`/api/v1/hse/jsas/${openId}`),
    enabled: !!openId,
  });

  // Seed the steps editor whenever a (draft) JSA loads or reloads.
  useEffect(() => {
    if (jsa) {
      setRows(
        jsa.steps.map((s: any) => ({
          task_description: s.task_description ?? "",
          hazards: s.hazards ?? "",
          controls: s.controls ?? "",
        })),
      );
    }
  }, [jsa]);

  const err = (e: unknown) =>
    notifications.show({ message: (e as Error).message, color: "red", autoClose: 8000 });
  const refreshAll = () => {
    qc.invalidateQueries({ queryKey: ["jsa", openId] });
    qc.invalidateQueries({ queryKey: ["/api/v1/hse/jsas"] });
  };

  const create = useMutation({
    mutationFn: () =>
      api<JSARow>("/api/v1/hse/jsas", {
        method: "POST",
        json: {
          title: f.title,
          activity_id: f.activity_id || undefined,
          site_id: f.site_id || undefined,
        },
      }),
    onSuccess: (res) => {
      notifications.show({ message: `JSA ${res.jsa_number} created`, color: "teal" });
      setNewModal(false);
      setF({ title: "", activity_id: null, site_id: null });
      qc.invalidateQueries({ queryKey: ["/api/v1/hse/jsas"] });
      setOpenId(res.id);
    },
    onError: err,
  });

  const saveSteps = useMutation({
    mutationFn: () =>
      api(`/api/v1/hse/jsas/${openId}/steps`, {
        method: "PUT",
        json: rows.map((s, idx) => ({
          step_no: idx + 1,
          task_description: s.task_description,
          hazards: s.hazards || null,
          controls: s.controls || null,
        })),
      }),
    onSuccess: () => {
      notifications.show({ message: "Steps saved", color: "teal" });
      refreshAll();
    },
    onError: err,
  });

  const transition = useMutation({
    mutationFn: (action: string) =>
      api(`/api/v1/hse/jsas/${openId}/transitions/${action}`, { method: "POST", json: {} }),
    onSuccess: refreshAll,
    onError: err,
  });

  const setRow = (idx: number, key: keyof StepRow, value: string) =>
    setRows((prev) => prev.map((row, i) => (i === idx ? { ...row, [key]: value } : row)));

  const isDraft = jsa?.status === "draft";

  return (
    <>
      <ListPage<JSARow>
        title="Job Safety Analyses"
        endpoint="/api/v1/hse/jsas"
        extraParams={{ status: status ?? undefined }}
        actions={<NewButton label="JSA" onClick={() => setNewModal(true)} />}
        onRowClick={(r) => setOpenId(r.id)}
        filters={
          <Select placeholder="Status" data={STATUSES} value={status} onChange={setStatus} clearable w={170} />
        }
        columns={[
          { key: "jsa_number", label: "JSA #" },
          { key: "title", label: "Title" },
          { key: "activity_id", label: "Activity", render: (r) => actName(r.activity_id) },
          { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
          { key: "review_date", label: "Review date", render: (r) => r.review_date ?? "—" },
        ]}
        emptyLabel="No JSAs yet — create the first one"
      />

      <Modal opened={newModal} onClose={() => setNewModal(false)} title="New JSA">
        <TextInput
          label="Title"
          required
          value={f.title}
          onChange={(e) => setF({ ...f, title: e.currentTarget.value })}
        />
        <ActivitySelect label="Activity" mt="xs" value={f.activity_id} onChange={(v) => setF({ ...f, activity_id: v })} />
        <SiteSelect label="Site" mt="xs" value={f.site_id} onChange={(v) => setF({ ...f, site_id: v })} />
        <Button fullWidth mt="md" disabled={!f.title} loading={create.isPending} onClick={() => create.mutate()}>
          Create JSA
        </Button>
      </Modal>

      <Modal
        opened={!!openId}
        onClose={() => setOpenId(null)}
        title={jsa ? `${jsa.jsa_number} — ${jsa.title}` : "JSA"}
        size="xl"
      >
        {jsaError ? (
          <Text c="red" size="sm">{String((jsaError as Error).message)}</Text>
        ) : jsaLoading || !jsa ? (
          <Center py="xl">
            <Loader />
          </Center>
        ) : (
          <>
            <Group justify="space-between" mb="sm">
              <StatusChip value={jsa.status} />
              <Group gap="xs">
                {jsa.status === "draft" && (
                  <Button size="compact-sm" onClick={() => transition.mutate("submit")} loading={transition.isPending}>
                    Submit for approval
                  </Button>
                )}
                {jsa.status === "pending_approval" && (
                  <>
                    <Button
                      size="compact-sm"
                      color="green"
                      onClick={() => transition.mutate("approve")}
                      loading={transition.isPending && transition.variables === "approve"}
                    >
                      Approve
                    </Button>
                    <Button
                      size="compact-sm"
                      color="red"
                      variant="light"
                      onClick={() => transition.mutate("reject")}
                      loading={transition.isPending && transition.variables === "reject"}
                    >
                      Reject
                    </Button>
                  </>
                )}
              </Group>
            </Group>

            {isDraft ? (
              <>
                <Table>
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th w={40}>#</Table.Th>
                      <Table.Th>Task</Table.Th>
                      <Table.Th>Hazards</Table.Th>
                      <Table.Th>Controls</Table.Th>
                      <Table.Th w={80} />
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {rows.map((s, idx) => (
                      <Table.Tr key={idx}>
                        <Table.Td>{idx + 1}</Table.Td>
                        <Table.Td>
                          <TextInput
                            size="xs"
                            value={s.task_description}
                            onChange={(e) => setRow(idx, "task_description", e.currentTarget.value)}
                          />
                        </Table.Td>
                        <Table.Td>
                          <TextInput
                            size="xs"
                            value={s.hazards}
                            onChange={(e) => setRow(idx, "hazards", e.currentTarget.value)}
                          />
                        </Table.Td>
                        <Table.Td>
                          <TextInput
                            size="xs"
                            value={s.controls}
                            onChange={(e) => setRow(idx, "controls", e.currentTarget.value)}
                          />
                        </Table.Td>
                        <Table.Td>
                          <Button
                            size="compact-xs"
                            color="red"
                            variant="subtle"
                            onClick={() => setRows((prev) => prev.filter((_, i) => i !== idx))}
                          >
                            Remove
                          </Button>
                        </Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
                {rows.length === 0 && (
                  <Text size="sm" c="dimmed" ta="center" py="sm">
                    No steps yet — add the first task
                  </Text>
                )}
                <Group mt="sm" justify="space-between">
                  <Button
                    size="compact-sm"
                    variant="light"
                    onClick={() => setRows((prev) => [...prev, { task_description: "", hazards: "", controls: "" }])}
                  >
                    Add step
                  </Button>
                  <Button
                    size="compact-sm"
                    disabled={rows.some((s) => !s.task_description)}
                    loading={saveSteps.isPending}
                    onClick={() => saveSteps.mutate()}
                  >
                    Save steps
                  </Button>
                </Group>
              </>
            ) : jsa.steps.length === 0 ? (
              <Text size="sm" c="dimmed">No steps recorded</Text>
            ) : (
              <Table>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th w={40}>#</Table.Th>
                    <Table.Th>Task</Table.Th>
                    <Table.Th>Hazards</Table.Th>
                    <Table.Th>Controls</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {jsa.steps.map((s: any) => (
                    <Table.Tr key={s.id}>
                      <Table.Td>{s.step_no}</Table.Td>
                      <Table.Td>{s.task_description}</Table.Td>
                      <Table.Td>{s.hazards ?? "—"}</Table.Td>
                      <Table.Td>{s.controls ?? "—"}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            )}
          </>
        )}
      </Modal>
    </>
  );
}
