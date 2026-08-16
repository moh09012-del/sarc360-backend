/** Risk 360 — scoring, hierarchy-of-controls, PPE/training links, related records. */
import { useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert, Button, Center, Grid, Loader, Modal, Select, SimpleGrid,
  Table, Text, Textarea,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { Field, RecordShell, Section } from "../../components/RecordShell";
import { StatusChip } from "../../components/StatusChip";
import { CourseSelect, EntitySelect } from "../../components/selects";

// Client-side fallback mirroring the server workflow map (used when the API
// does not return allowed_transitions).
const RISK_NEXT: Record<string, string[]> = {
  open: ["under_review", "accepted", "closed"],
  under_review: ["open", "accepted", "closed"],
  accepted: ["under_review", "closed"],
  closed: [],
};
const TRANSITION_LABELS: Record<string, string> = {
  under_review: "Send for review",
  accepted: "Accept",
  closed: "Close",
  open: "Reopen",
};
const TRANSITION_COLORS: Record<string, string | undefined> = {
  closed: "green",
  open: "gray",
  accepted: "teal",
  under_review: undefined,
};

export default function RiskDetail() {
  const { id } = useParams();
  const qc = useQueryClient();
  const [controlModal, setControlModal] = useState(false);
  const [ppeModal, setPpeModal] = useState(false);
  const [trainModal, setTrainModal] = useState(false);
  const [control, setControl] = useState({
    description: "",
    hierarchy_level: "engineering",
    control_type: "existing",
  });
  const [ppeId, setPpeId] = useState<string | null>(null);
  const [courseId, setCourseId] = useState<string | null>(null);

  const { data, isLoading, error } = useQuery({
    queryKey: ["risk", id],
    queryFn: () => api<any>(`/api/v1/hse/risks/${id}/full`),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["risk", id] });
  const err = (e: unknown) =>
    notifications.show({ message: (e as Error).message, color: "red", autoClose: 8000 });

  const transition = useMutation({
    mutationFn: (action: string) =>
      api(`/api/v1/hse/risks/${id}/transitions/${action}`, { method: "POST", json: {} }),
    onSuccess: refresh,
    onError: err,
  });
  const addControl = useMutation({
    mutationFn: () => api(`/api/v1/hse/risks/${id}/controls`, { method: "POST", json: control }),
    onSuccess: () => {
      setControlModal(false);
      setControl({ description: "", hierarchy_level: "engineering", control_type: "existing" });
      refresh();
    },
    onError: err,
  });
  const addPpe = useMutation({
    mutationFn: () => api(`/api/v1/hse/risks/${id}/ppe/${ppeId}`, { method: "POST" }),
    onSuccess: () => { setPpeModal(false); setPpeId(null); refresh(); },
    onError: err,
  });
  const addTraining = useMutation({
    mutationFn: () => api(`/api/v1/hse/risks/${id}/training/${courseId}`, { method: "POST" }),
    onSuccess: () => { setTrainModal(false); setCourseId(null); refresh(); },
    onError: err,
  });

  if (error) return <Alert color="red">{String((error as Error).message)}</Alert>;
  if (isLoading || !data)
    return (
      <Center py="xl">
        <Loader />
      </Center>
    );

  const r = data;
  const allowed: string[] = r.allowed_transitions ?? RISK_NEXT[r.status] ?? [];

  return (
    <RecordShell
      refLabel={r.risk_number}
      title={r.title}
      status={r.status}
      backTo="/risks"
      backLabel="Risk register"
      actions={allowed.map((a) => (
        <Button
          key={a}
          size="sm"
          color={TRANSITION_COLORS[a]}
          variant={a === "open" ? "default" : "filled"}
          onClick={() => transition.mutate(a)}
          loading={transition.isPending && transition.variables === a}
        >
          {TRANSITION_LABELS[a] ?? a}
        </Button>
      ))}
    >
      <Section title="Details">
        <SimpleGrid cols={{ base: 2, md: 4 }} spacing="sm">
          <Field label="Hazard" value={r.hazard_name} />
          <Field label="Activity" value={r.activity_name} />
          <Field label="Site" value={r.site_name} />
          <Field label="Location" value={r.location_name} />
          <Field
            label="Initial risk"
            value={
              <>
                {`${r.initial_likelihood} × ${r.initial_severity} = ${r.initial_score} `}
                {r.initial_level && <StatusChip value={r.initial_level} />}
              </>
            }
          />
          <Field
            label="Residual risk"
            value={
              r.residual_score == null ? (
                "—"
              ) : (
                <>
                  {`${r.residual_likelihood} × ${r.residual_severity} = ${r.residual_score} `}
                  {r.residual_level && <StatusChip value={r.residual_level} />}
                </>
              )
            }
          />
          <Field label="Owner" value={r.owner_user_id} />
          <Field label="Review date" value={r.review_date} />
        </SimpleGrid>
        {r.cause && <Field label="Cause" value={<Text size="sm" style={{ whiteSpace: "pre-wrap" }}>{r.cause}</Text>} />}
        {r.consequence && (
          <Field label="Consequence" value={<Text size="sm" style={{ whiteSpace: "pre-wrap" }}>{r.consequence}</Text>} />
        )}
      </Section>

      <Section
        title={`Controls (${r.controls.length})`}
        actions={<Button size="compact-sm" onClick={() => setControlModal(true)}>Add control</Button>}
      >
        {r.controls.length === 0 ? (
          <Text size="sm" c="dimmed">No controls recorded</Text>
        ) : (
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Hierarchy</Table.Th>
                <Table.Th>Description</Table.Th>
                <Table.Th>Type</Table.Th>
                <Table.Th>Status</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {r.controls.map((c: any) => (
                <Table.Tr key={c.id}>
                  <Table.Td><StatusChip value={c.hierarchy_level} /></Table.Td>
                  <Table.Td>{c.description}</Table.Td>
                  <Table.Td>{c.control_type}</Table.Td>
                  <Table.Td><StatusChip value={c.status} /></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Section>

      <Grid>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Section
            title={`Linked PPE (${r.ppe_items.length})`}
            actions={<Button size="compact-sm" variant="light" onClick={() => setPpeModal(true)}>Link PPE</Button>}
          >
            {r.ppe_items.length === 0 ? (
              <Text size="sm" c="dimmed">No PPE linked</Text>
            ) : (
              r.ppe_items.map((p: any) => (
                <Text key={p.id} size="sm">
                  {p.code} — {p.name}
                </Text>
              ))
            )}
          </Section>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Section
            title={`Linked training (${r.training_courses.length})`}
            actions={<Button size="compact-sm" variant="light" onClick={() => setTrainModal(true)}>Link course</Button>}
          >
            {r.training_courses.length === 0 ? (
              <Text size="sm" c="dimmed">No training linked</Text>
            ) : (
              r.training_courses.map((c: any) => (
                <Text key={c.id} size="sm">
                  {c.code} — {c.title}
                </Text>
              ))
            )}
          </Section>
        </Grid.Col>
      </Grid>

      <Section title={`Related incidents (${r.incidents.length})`}>
        {r.incidents.length === 0 ? (
          <Text size="sm" c="dimmed">No incidents linked to this risk</Text>
        ) : (
          <Table>
            <Table.Tbody>
              {r.incidents.map((i: any) => (
                <Table.Tr key={i.id}>
                  <Table.Td>{i.incident_number}</Table.Td>
                  <Table.Td>{i.title}</Table.Td>
                  <Table.Td>Severity {i.severity}</Table.Td>
                  <Table.Td>{new Date(i.occurred_at).toLocaleDateString()}</Table.Td>
                  <Table.Td><StatusChip value={i.status} /></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Section>

      <Section title={`Open actions (${r.open_actions.length})`}>
        {r.open_actions.length === 0 ? (
          <Text size="sm" c="dimmed">No open actions</Text>
        ) : (
          <Table>
            <Table.Tbody>
              {r.open_actions.map((a: any) => (
                <Table.Tr key={a.id}>
                  <Table.Td>{a.action_number}</Table.Td>
                  <Table.Td>{a.title}</Table.Td>
                  <Table.Td>{a.due_date}</Table.Td>
                  <Table.Td><StatusChip value={a.status} /></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Section>

      <Modal opened={controlModal} onClose={() => setControlModal(false)} title="Add control">
        <Textarea
          label="Description"
          required
          value={control.description}
          onChange={(e) => setControl({ ...control, description: e.currentTarget.value })}
        />
        <Select
          label="Hierarchy level"
          mt="xs"
          data={["elimination", "substitution", "engineering", "administrative", "ppe"]}
          value={control.hierarchy_level}
          onChange={(v) => setControl({ ...control, hierarchy_level: v ?? "engineering" })}
        />
        <Select
          label="Control type"
          mt="xs"
          data={["existing", "additional"]}
          value={control.control_type}
          onChange={(v) => setControl({ ...control, control_type: v ?? "existing" })}
        />
        <Button
          fullWidth
          mt="md"
          disabled={!control.description}
          loading={addControl.isPending}
          onClick={() => addControl.mutate()}
        >
          Add
        </Button>
      </Modal>

      <Modal opened={ppeModal} onClose={() => setPpeModal(false)} title="Link PPE item">
        <EntitySelect endpoint="/api/v1/hse/ppe-items" label="PPE item" value={ppeId} onChange={setPpeId} />
        <Button fullWidth mt="md" disabled={!ppeId} loading={addPpe.isPending} onClick={() => addPpe.mutate()}>
          Link
        </Button>
      </Modal>

      <Modal opened={trainModal} onClose={() => setTrainModal(false)} title="Link training course">
        <CourseSelect label="Course" value={courseId} onChange={setCourseId} />
        <Button fullWidth mt="md" disabled={!courseId} loading={addTraining.isPending} onClick={() => addTraining.mutate()}>
          Link
        </Button>
      </Modal>
    </RecordShell>
  );
}
