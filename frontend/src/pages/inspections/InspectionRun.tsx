/** Mobile checklist runner: start → answer big-tap cards → save → complete → findings. */
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert, Button, Center, Group, Loader, Modal, Paper, SegmentedControl,
  Select, SimpleGrid, Stack, Table, Text, Textarea, TextInput,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { Field, RecordShell, Section } from "../../components/RecordShell";
import { StatusChip } from "../../components/StatusChip";

interface AnswerState {
  answer: string | null;
  notes: string;
  showNotes: boolean;
}

const ANSWER_OPTIONS = [
  { label: "OK", value: "ok" },
  { label: "Not OK", value: "not_ok" },
  { label: "N/A", value: "na" },
];

export default function InspectionRun() {
  const { id } = useParams();
  const qc = useQueryClient();
  const [answers, setAnswers] = useState<Record<string, AnswerState>>({});
  const [findingFor, setFindingFor] = useState<string | null>(null); // response id the modal was opened from
  const [finding, setFinding] = useState({
    classification: "nc_minor",
    severity: "medium",
    description: "",
  });

  const { data, isLoading, error } = useQuery({
    queryKey: ["inspection", id],
    queryFn: () => api<any>(`/api/v1/hse/inspections/${id}`),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["inspection", id] });
  const err = (e: unknown) =>
    notifications.show({ message: (e as Error).message, color: "red", autoClose: 8000 });

  const insp = data?.inspection ?? data;
  const responses: any[] = insp?.responses ?? data?.responses ?? [];
  const findings: any[] = insp?.findings ?? data?.findings ?? [];

  // Seed local answer state from the server, without clobbering in-flight edits.
  useEffect(() => {
    if (!responses.length) return;
    setAnswers((prev) => {
      const next = { ...prev };
      for (const r of responses) {
        if (!next[r.id]) {
          next[r.id] = { answer: r.answer ?? null, notes: r.notes ?? "", showNotes: Boolean(r.notes) };
        }
      }
      return next;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data]);

  const start = useMutation({
    mutationFn: () => api(`/api/v1/hse/inspections/${id}/start`, { method: "POST", json: {} }),
    onSuccess: refresh,
    onError: err,
  });
  const saveAll = useMutation({
    mutationFn: () =>
      api(`/api/v1/hse/inspections/${id}/responses`, {
        method: "PUT",
        json: responses
          .filter((r) => answers[r.id]?.answer)
          .map((r) => ({
            response_id: r.id,
            answer: answers[r.id].answer,
            notes: answers[r.id].notes || null,
          })),
      }),
    onSuccess: () => {
      notifications.show({ message: "Answers saved", color: "teal" });
      refresh();
    },
    onError: err,
  });
  const complete = useMutation({
    mutationFn: () => api<any>(`/api/v1/hse/inspections/${id}/complete`, { method: "POST", json: {} }),
    onSuccess: (res) => {
      const score = res?.score_pct ?? res?.inspection?.score_pct;
      notifications.show({
        message: score == null ? "Inspection completed" : `Inspection completed — score ${score}%`,
        color: "teal",
        autoClose: 8000,
      });
      refresh();
    },
    onError: err,
  });
  const raiseFinding = useMutation({
    mutationFn: () => api(`/api/v1/hse/inspections/${id}/findings`, { method: "POST", json: finding }),
    onSuccess: () => {
      notifications.show({ message: "Finding raised", color: "teal" });
      setFindingFor(null);
      setFinding({ classification: "nc_minor", severity: "medium", description: "" });
      refresh();
    },
    onError: err,
  });
  const close = useMutation({
    mutationFn: () => api(`/api/v1/hse/inspections/${id}/transitions/close`, { method: "POST", json: {} }),
    onSuccess: refresh,
    onError: err,
  });

  if (error) return <Alert color="red">{String((error as Error).message)}</Alert>;
  if (isLoading || !insp)
    return (
      <Center py="xl">
        <Loader />
      </Center>
    );

  const questionOf = (r: any) => r.question_text ?? r.question ?? r.text ?? "";
  const inProgress = insp.status === "in_progress";
  const done = insp.status === "completed" || insp.status === "closed";

  return (
    <RecordShell
      refLabel={insp.inspection_number}
      title={insp.title}
      status={insp.status}
      backTo="/inspections"
      backLabel="Inspections"
      actions={
        <>
          {inProgress && (
            <Button size="sm" color="green" onClick={() => complete.mutate()} loading={complete.isPending}>
              Complete
            </Button>
          )}
          {insp.status === "completed" && (
            <Button size="sm" color="green" onClick={() => close.mutate()} loading={close.isPending}>
              Close inspection
            </Button>
          )}
        </>
      }
    >
      <Section title="Overview">
        <SimpleGrid cols={{ base: 2, md: 4 }} spacing="sm">
          <Field label="Scheduled" value={insp.scheduled_date} />
          <Field label="Site" value={insp.site_name} />
          <Field label="Location" value={insp.location_name} />
          <Field label="Score" value={insp.score_pct == null ? "—" : `${insp.score_pct}%`} />
        </SimpleGrid>
      </Section>

      {insp.status === "scheduled" ? (
        <Center py={60}>
          <Button size="xl" onClick={() => start.mutate()} loading={start.isPending}>
            Start inspection
          </Button>
        </Center>
      ) : (
        <Section
          title={`Checklist (${responses.length})`}
          actions={
            inProgress && (
              <Button size="compact-sm" onClick={() => saveAll.mutate()} loading={saveAll.isPending}>
                Save all answers
              </Button>
            )
          }
        >
          {responses.length === 0 ? (
            <Text size="sm" c="dimmed">No checklist items</Text>
          ) : (
            <Stack gap="sm">
              {responses.map((r) => {
                const a = answers[r.id] ?? { answer: r.answer ?? null, notes: r.notes ?? "", showNotes: false };
                return (
                  <Paper key={r.id} p="md">
                    <Group justify="space-between" wrap="nowrap" align="flex-start">
                      <Text size="sm" fw={500}>
                        {questionOf(r)}
                      </Text>
                      {done && a.answer && <StatusChip value={a.answer === "ok" ? "pass" : a.answer === "not_ok" ? "fail" : "not_applicable"} />}
                    </Group>
                    {inProgress ? (
                      <>
                        <SegmentedControl
                          fullWidth
                          size="md"
                          mt="sm"
                          data={ANSWER_OPTIONS}
                          value={a.answer ?? ""}
                          onChange={(v) => setAnswers((prev) => ({ ...prev, [r.id]: { ...a, answer: v } }))}
                        />
                        <Group mt={6}>
                          <Button
                            size="compact-xs"
                            variant="subtle"
                            onClick={() =>
                              setAnswers((prev) => ({ ...prev, [r.id]: { ...a, showNotes: !a.showNotes } }))
                            }
                          >
                            {a.showNotes ? "Hide notes" : "Notes"}
                          </Button>
                        </Group>
                        {a.showNotes && (
                          <TextInput
                            mt={4}
                            placeholder="Notes…"
                            value={a.notes}
                            onChange={(e) =>
                              setAnswers((prev) => ({ ...prev, [r.id]: { ...a, notes: e.currentTarget.value } }))
                            }
                          />
                        )}
                      </>
                    ) : (
                      <>
                        {a.notes && (
                          <Text size="sm" c="dimmed" mt={4}>
                            {a.notes}
                          </Text>
                        )}
                        {done && a.answer === "not_ok" && insp.status === "completed" && (
                          <Button
                            size="compact-sm"
                            mt="xs"
                            color="orange"
                            variant="light"
                            onClick={() => {
                              setFindingFor(r.id);
                              setFinding({ classification: "nc_minor", severity: "medium", description: "" });
                            }}
                          >
                            Raise finding
                          </Button>
                        )}
                      </>
                    )}
                  </Paper>
                );
              })}
            </Stack>
          )}
        </Section>
      )}

      {(done || findings.length > 0) && (
        <Section title={`Findings (${findings.length})`}>
          {findings.length === 0 ? (
            <Text size="sm" c="dimmed">No findings raised</Text>
          ) : (
            <Table>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Classification</Table.Th>
                  <Table.Th>Severity</Table.Th>
                  <Table.Th>Description</Table.Th>
                  <Table.Th>Status</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {findings.map((fd: any) => (
                  <Table.Tr key={fd.id}>
                    <Table.Td><StatusChip value={fd.classification} /></Table.Td>
                    <Table.Td><StatusChip value={fd.severity} /></Table.Td>
                    <Table.Td>{fd.description}</Table.Td>
                    <Table.Td><StatusChip value={fd.status} /></Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          )}
        </Section>
      )}

      <Modal opened={!!findingFor} onClose={() => setFindingFor(null)} title="Raise finding">
        <Select
          label="Classification"
          data={["nc_major", "nc_minor", "observation", "ofi"]}
          value={finding.classification}
          onChange={(v) => setFinding({ ...finding, classification: v ?? "nc_minor" })}
        />
        <Select
          label="Severity"
          mt="xs"
          data={["low", "medium", "high", "critical"]}
          value={finding.severity}
          onChange={(v) => setFinding({ ...finding, severity: v ?? "medium" })}
        />
        <Textarea
          label="Description"
          required
          mt="xs"
          value={finding.description}
          onChange={(e) => setFinding({ ...finding, description: e.currentTarget.value })}
        />
        <Button
          fullWidth
          mt="md"
          disabled={!finding.description}
          loading={raiseFinding.isPending}
          onClick={() => raiseFinding.mutate()}
        >
          Raise finding
        </Button>
      </Modal>
    </RecordShell>
  );
}
