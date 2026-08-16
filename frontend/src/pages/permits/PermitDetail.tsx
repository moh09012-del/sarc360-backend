/** Permit 360 — one screen shows everything and drives the whole lifecycle. */
import { useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert, Badge, Button, Center, Grid, Group, Loader, Modal, NumberInput,
  SimpleGrid, Table, Text, Textarea, TextInput,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { Field, RecordShell, Section } from "../../components/RecordShell";
import { StatusChip } from "../../components/StatusChip";
import { PersonSelect } from "../../components/selects";

const TRANSITION_LABELS: Record<string, string> = {
  submit: "Submit for approval", issue: "Issue permit", activate: "Start work",
  suspend: "Suspend", resume: "Resume", close: "Close permit", cancel: "Cancel",
  "receiver-signoff": "Receiver sign-off",
};

export default function PermitDetail() {
  const { id } = useParams();
  const qc = useQueryClient();
  const [gasModal, setGasModal] = useState(false);
  const [workerModal, setWorkerModal] = useState(false);
  const [reason, setReason] = useState("");
  const [gas, setGas] = useState<{ [k: string]: number | string }>({});
  const [newWorker, setNewWorker] = useState<string | null>(null);

  const { data, isLoading, error } = useQuery({
    queryKey: ["permit", id],
    queryFn: () => api<any>(`/api/v1/hse/permits/${id}/full`),
  });

  const refresh = () => qc.invalidateQueries({ queryKey: ["permit", id] });

  const transition = useMutation({
    mutationFn: (action: string) =>
      api(`/api/v1/hse/permits/${id}/transitions/${action}`, {
        method: "POST",
        json: { reason: reason || undefined, notes: reason || undefined },
      }),
    onSuccess: () => {
      setReason("");
      refresh();
    },
    onError: (e) =>
      notifications.show({ title: "Blocked", message: (e as Error).message, color: "red", autoClose: 8000 }),
  });

  const decide = useMutation({
    mutationFn: ({ step, decision }: { step: number; decision: string }) =>
      api(`/api/v1/hse/permits/${id}/approvals/${step}/decide`, {
        method: "POST",
        json: { decision, comments: reason || undefined },
      }),
    onSuccess: refresh,
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  const verify = useMutation({
    mutationFn: () => api(`/api/v1/hse/permits/${id}/verify-workers`),
    onSuccess: refresh,
  });

  const addGas = useMutation({
    mutationFn: () =>
      api(`/api/v1/hse/permits/${id}/gas-tests`, {
        method: "POST",
        json: {
          oxygen_pct: gas.o2 ?? null, lel_pct: gas.lel ?? null,
          h2s_ppm: gas.h2s ?? null, co_ppm: gas.co ?? null,
        },
      }),
    onSuccess: () => {
      setGasModal(false);
      setGas({});
      refresh();
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  const setWorkers = useMutation({
    mutationFn: (personIds: { person_id: string; role_in_permit: string }[]) =>
      api(`/api/v1/hse/permits/${id}/workers`, { method: "PUT", json: personIds }),
    onSuccess: () => {
      setWorkerModal(false);
      setNewWorker(null);
      refresh();
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  if (error) return <Alert color="red">{String((error as Error).message)}</Alert>;
  if (isLoading || !data)
    return (
      <Center py="xl">
        <Loader />
      </Center>
    );

  const p = data.permit;
  const canEditWorkers = ["draft", "submitted", "rejected"].includes(p.status);

  return (
    <RecordShell
      refLabel={p.permit_number}
      title={p.title}
      status={p.status}
      backTo="/permits"
      backLabel="Permits"
      actions={
        <>
          {data.allowed_transitions.includes("submitted") && (
            <Button size="sm" onClick={() => transition.mutate("submit")}>
              {TRANSITION_LABELS.submit}
            </Button>
          )}
          {p.status === "approved" && (
            <Button size="sm" onClick={() => transition.mutate("issue")}>
              {TRANSITION_LABELS.issue}
            </Button>
          )}
          {p.status === "issued" && (
            <Button size="sm" onClick={() => transition.mutate("activate")}>
              {TRANSITION_LABELS.activate}
            </Button>
          )}
          {p.status === "active" && (
            <>
              <Button size="sm" color="orange" variant="light" onClick={() => transition.mutate("suspend")}>
                Suspend
              </Button>
              {!p.receiver_signed_at && (
                <Button size="sm" variant="light" onClick={() => transition.mutate("receiver-signoff")}>
                  Receiver sign-off
                </Button>
              )}
              <Button size="sm" color="green" onClick={() => transition.mutate("close")}>
                Close
              </Button>
            </>
          )}
          {p.status === "suspended" && (
            <>
              <Button size="sm" onClick={() => transition.mutate("resume")}>
                Resume
              </Button>
              <Button size="sm" color="green" onClick={() => transition.mutate("close")}>
                Close
              </Button>
            </>
          )}
          {["draft", "submitted", "approved", "issued"].includes(p.status) && (
            <Button size="sm" color="red" variant="subtle" onClick={() => transition.mutate("cancel")}>
              Cancel
            </Button>
          )}
        </>
      }
    >
      {p.status === "suspended" && p.suspension_reason && (
        <Alert color="orange" title="Suspended">
          {p.suspension_reason}
        </Alert>
      )}
      <TextInput
        placeholder="Reason / notes for the next action (required for suspend)"
        value={reason}
        onChange={(e) => setReason(e.currentTarget.value)}
        size="sm"
      />

      <Grid>
        <Grid.Col span={{ base: 12, md: 7 }}>
          <Section title="Details">
            <SimpleGrid cols={{ base: 2, md: 3 }} spacing="sm">
              <Field label="Type" value={<Badge variant="light">{data.permit_type.name}</Badge>} />
              <Field label="Activity" value={data.activity_name} />
              <Field label="Site" value={data.site_name} />
              <Field label="Location" value={data.location_name} />
              <Field label="Contractor" value={data.contractor_name} />
              <Field label="Receiver" value={data.receiver_name} />
              <Field label="Valid from" value={p.valid_from && new Date(p.valid_from).toLocaleString()} />
              <Field label="Valid to" value={p.valid_to && new Date(p.valid_to).toLocaleString()} />
              <Field
                label="JSA"
                value={data.jsa ? `${data.jsa.jsa_number} (${data.jsa.status})` : "—"}
              />
              <Field
                label="Risk"
                value={data.risk ? `${data.risk.risk_number} (score ${data.risk.initial_score})` : "—"}
              />
              <Field label="Receiver signed" value={p.receiver_signed_at ? "yes" : "no"} />
            </SimpleGrid>
            {p.precautions && (
              <Field label="Precautions" value={<Text size="sm" style={{ whiteSpace: "pre-wrap" }}>{p.precautions}</Text>} />
            )}
          </Section>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 5 }}>
          <Section title="Approvals">
            {data.approvals.length === 0 ? (
              <Text size="sm" c="dimmed">
                Created on submission
              </Text>
            ) : (
              <Table>
                <Table.Tbody>
                  {data.approvals.map((a: any) => (
                    <Table.Tr key={a.step_no}>
                      <Table.Td>Step {a.step_no}</Table.Td>
                      <Table.Td>
                        <StatusChip value={a.decision} />
                      </Table.Td>
                      <Table.Td>
                        {a.decision === "pending" && p.status === "submitted" && (
                          <Group gap={4}>
                            <Button size="compact-xs" onClick={() => decide.mutate({ step: a.step_no, decision: "approved" })}>
                              Approve
                            </Button>
                            <Button size="compact-xs" color="red" variant="light" onClick={() => decide.mutate({ step: a.step_no, decision: "rejected" })}>
                              Reject
                            </Button>
                          </Group>
                        )}
                      </Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            )}
          </Section>
        </Grid.Col>
      </Grid>

      <Section
        title="Workers & competency"
        actions={
          <Group gap="xs">
            <Button size="compact-sm" variant="light" onClick={() => verify.mutate()} loading={verify.isPending}>
              Verify competency
            </Button>
            {canEditWorkers && (
              <Button size="compact-sm" onClick={() => setWorkerModal(true)}>
                Edit workers
              </Button>
            )}
          </Group>
        }
      >
        {data.workers.length === 0 ? (
          <Text size="sm" c="dimmed">
            No workers assigned yet
          </Text>
        ) : (
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Worker</Table.Th>
                <Table.Th>Role</Table.Th>
                <Table.Th>Competency</Table.Th>
                <Table.Th>Notes</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.workers.map((w: any) => (
                <Table.Tr key={w.id}>
                  <Table.Td>
                    {w.full_name} <Text span size="xs" c="dimmed">{w.person_number}</Text>
                  </Table.Td>
                  <Table.Td>{w.role_in_permit}</Table.Td>
                  <Table.Td>
                    {w.competency_verified === null ? (
                      <Badge color="gray" variant="light">not verified</Badge>
                    ) : w.competency_verified ? (
                      <Badge color="teal" variant="light">✓ verified</Badge>
                    ) : (
                      <Badge color="red" variant="light">✗ failed</Badge>
                    )}
                  </Table.Td>
                  <Table.Td>
                    <Text size="xs" c="dimmed">
                      {w.verification_notes}
                    </Text>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Section>

      <Grid>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Section
            title="Gas tests"
            actions={
              data.permit_type.requires_gas_test && (
                <Button size="compact-sm" onClick={() => setGasModal(true)}>
                  Record test
                </Button>
              )
            }
          >
            {data.gas_tests.length === 0 ? (
              <Text size="sm" c="dimmed">
                {data.permit_type.requires_gas_test ? "Required before issue — none recorded" : "Not required"}
              </Text>
            ) : (
              <Table>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>Time</Table.Th>
                    <Table.Th>O₂%</Table.Th>
                    <Table.Th>LEL%</Table.Th>
                    <Table.Th>H₂S</Table.Th>
                    <Table.Th>CO</Table.Th>
                    <Table.Th>Result</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {data.gas_tests.map((g: any) => (
                    <Table.Tr key={g.id}>
                      <Table.Td>{new Date(g.tested_at).toLocaleString()}</Table.Td>
                      <Table.Td>{g.oxygen_pct ?? "—"}</Table.Td>
                      <Table.Td>{g.lel_pct ?? "—"}</Table.Td>
                      <Table.Td>{g.h2s_ppm ?? "—"}</Table.Td>
                      <Table.Td>{g.co_ppm ?? "—"}</Table.Td>
                      <Table.Td>
                        <StatusChip value={g.result} />
                      </Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            )}
          </Section>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Section title="Isolations">
            {data.isolations.length === 0 ? (
              <Text size="sm" c="dimmed">
                {data.permit_type.requires_isolation ? "Required before issue — none recorded" : "Not required"}
              </Text>
            ) : (
              <Table>
                <Table.Tbody>
                  {data.isolations.map((i: any) => (
                    <Table.Tr key={i.id}>
                      <Table.Td>{i.isolation_point}</Table.Td>
                      <Table.Td>
                        {i.removed_at ? (
                          <Badge color="green" variant="light">removed ✓</Badge>
                        ) : i.applied_at ? (
                          <Badge color="orange" variant="light">applied</Badge>
                        ) : (
                          <Badge color="gray" variant="light">planned</Badge>
                        )}
                      </Table.Td>
                      <Table.Td>
                        {!i.applied_at && (
                          <Button size="compact-xs" variant="light" onClick={() =>
                            api(`/api/v1/hse/permits/${id}/isolations/${i.id}`, { method: "PATCH", json: { action: "apply" } }).then(refresh)
                          }>
                            Apply
                          </Button>
                        )}
                        {i.applied_at && !i.removed_at && (
                          <Button size="compact-xs" variant="light" color="green" onClick={() =>
                            api(`/api/v1/hse/permits/${id}/isolations/${i.id}`, { method: "PATCH", json: { action: "remove" } }).then(refresh)
                          }>
                            Remove & verify
                          </Button>
                        )}
                      </Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            )}
          </Section>
        </Grid.Col>
      </Grid>

      <Modal opened={gasModal} onClose={() => setGasModal(false)} title="Record gas test">
        <SimpleGrid cols={2}>
          <NumberInput label="O₂ %" value={gas.o2 as number} onChange={(v) => setGas((g) => ({ ...g, o2: v }))} decimalScale={1} />
          <NumberInput label="LEL %" value={gas.lel as number} onChange={(v) => setGas((g) => ({ ...g, lel: v }))} decimalScale={1} />
          <NumberInput label="H₂S ppm" value={gas.h2s as number} onChange={(v) => setGas((g) => ({ ...g, h2s: v }))} decimalScale={1} />
          <NumberInput label="CO ppm" value={gas.co as number} onChange={(v) => setGas((g) => ({ ...g, co: v }))} decimalScale={1} />
        </SimpleGrid>
        <Button fullWidth mt="md" onClick={() => addGas.mutate()} loading={addGas.isPending}>
          Save — result is auto-evaluated
        </Button>
      </Modal>

      <Modal opened={workerModal} onClose={() => setWorkerModal(false)} title="Add worker">
        <PersonSelect label="Person" value={newWorker} onChange={setNewWorker} />
        <Button
          fullWidth
          mt="md"
          disabled={!newWorker}
          onClick={() =>
            setWorkers.mutate([
              ...data.workers.map((w: any) => ({ person_id: w.person_id, role_in_permit: w.role_in_permit ?? "worker" })),
              { person_id: newWorker!, role_in_permit: "worker" },
            ])
          }
        >
          Add to permit
        </Button>
      </Modal>
    </RecordShell>
  );
}
