/** Incident 360 — investigation, causes, involved persons, CAPA actions. */
import { useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert, Badge, Button, Center, Grid, Group, Loader, Modal, Select,
  SimpleGrid, Table, Text, Textarea, TextInput,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { Field, RecordShell, Section } from "../../components/RecordShell";
import { StatusChip } from "../../components/StatusChip";
import { PersonSelect } from "../../components/selects";

export default function IncidentDetail() {
  const { id } = useParams();
  const qc = useQueryClient();
  const [personModal, setPersonModal] = useState(false);
  const [actionModal, setActionModal] = useState(false);
  const [causeModal, setCauseModal] = useState(false);
  const [person, setPerson] = useState<{ person_id: string | null; role: string; injury_classification: string | null }>({ person_id: null, role: "involved", injury_classification: null });
  const [action, setAction] = useState({ title: "", due_date: "", priority: "medium" });
  const [cause, setCause] = useState({ level: "root", description: "" });
  const [inv, setInv] = useState<Record<string, string> | null>(null);

  const { data, isLoading, error } = useQuery({
    queryKey: ["incident", id],
    queryFn: () => api<any>(`/api/v1/hse/incidents/${id}/full`),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: ["incident", id] });
  const err = (e: unknown) =>
    notifications.show({ message: (e as Error).message, color: "red", autoClose: 8000 });

  const transition = useMutation({
    mutationFn: (action: string) =>
      api(`/api/v1/hse/incidents/${id}/transitions/${action}`, { method: "POST", json: {} }),
    onSuccess: refresh,
    onError: err,
  });
  const addPerson = useMutation({
    mutationFn: () => api(`/api/v1/hse/incidents/${id}/persons`, { method: "POST", json: person }),
    onSuccess: () => { setPersonModal(false); refresh(); },
    onError: err,
  });
  const addAction = useMutation({
    mutationFn: () =>
      api(`/api/v1/hse/actions`, {
        method: "POST",
        json: { ...action, source_type: "incident", source_id: id },
      }),
    onSuccess: () => { setActionModal(false); refresh(); },
    onError: err,
  });
  const addCause = useMutation({
    mutationFn: () => api(`/api/v1/hse/incidents/${id}/investigation/causes`, { method: "POST", json: cause }),
    onSuccess: () => { setCauseModal(false); refresh(); },
    onError: err,
  });
  const saveInv = useMutation({
    mutationFn: () => api(`/api/v1/hse/incidents/${id}/investigation`, { method: "PATCH", json: inv }),
    onSuccess: () => { setInv(null); refresh(); },
    onError: err,
  });

  if (error) return <Alert color="red">{String((error as Error).message)}</Alert>;
  if (isLoading || !data)
    return (
      <Center py="xl">
        <Loader />
      </Center>
    );

  const i = data.incident;
  const investigation = data.investigation;

  return (
    <RecordShell
      refLabel={i.incident_number}
      title={i.title}
      status={i.status}
      backTo="/incidents"
      backLabel="Incidents"
      actions={
        <>
          {i.status === "reported" && (
            <Button size="sm" onClick={() => transition.mutate("start_investigation")}>
              Start investigation
            </Button>
          )}
          {i.status === "under_investigation" && (
            <Button size="sm" onClick={() => transition.mutate("submit_for_approval")}>
              Submit for approval
            </Button>
          )}
          {i.status === "pending_approval" && (
            <Button size="sm" color="green" onClick={() => transition.mutate("close")}>
              Approve & close
            </Button>
          )}
        </>
      }
    >
      <Section title="Details">
        <SimpleGrid cols={{ base: 2, md: 4 }} spacing="sm">
          <Field label="Category" value={<Badge variant="light">{data.category_name}</Badge>} />
          <Field label="Severity" value={i.severity} />
          <Field label="Recordable" value={i.is_recordable ? "yes" : "no"} />
          <Field label="Lost days" value={i.lost_days} />
          <Field label="Occurred" value={new Date(i.occurred_at).toLocaleString()} />
          <Field label="Site" value={data.site_name} />
          <Field label="Location" value={data.location_name} />
          <Field label="Contractor" value={data.contractor_name} />
        </SimpleGrid>
        <Text size="sm" mt="sm" style={{ whiteSpace: "pre-wrap" }}>
          {i.description}
        </Text>
        {i.immediate_actions && (
          <Field label="Immediate actions" value={<Text size="sm">{i.immediate_actions}</Text>} />
        )}
      </Section>

      <Grid>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Section
            title="People involved"
            actions={<Button size="compact-sm" onClick={() => setPersonModal(true)}>Add person</Button>}
          >
            {data.persons.length === 0 ? (
              <Text size="sm" c="dimmed">None recorded</Text>
            ) : (
              <Table>
                <Table.Tbody>
                  {data.persons.map((p: any) => (
                    <Table.Tr key={p.id}>
                      <Table.Td>{p.full_name}</Table.Td>
                      <Table.Td><Badge size="sm" variant="light">{p.role}</Badge></Table.Td>
                      <Table.Td>{p.injury_classification && <StatusChip value={p.injury_classification} />}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            )}
          </Section>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Section
            title="Investigation"
            actions={
              investigation && i.status === "under_investigation" && (
                <Button size="compact-sm" variant="light" onClick={() => setInv({
                  methodology: investigation.methodology ?? "",
                  root_causes: investigation.root_causes ?? "",
                  findings: investigation.findings ?? "",
                  status: investigation.status,
                })}>
                  Edit
                </Button>
              )
            }
          >
            {!investigation ? (
              <Text size="sm" c="dimmed">Starts when the incident moves to investigation</Text>
            ) : inv ? (
              <>
                <Select label="Methodology" data={["5_whys", "fishbone", "taproot", "other"]} value={inv.methodology} onChange={(v) => setInv({ ...inv, methodology: v ?? "" })} />
                <Textarea label="Root causes" mt="xs" value={inv.root_causes} onChange={(e) => setInv({ ...inv, root_causes: e.currentTarget.value })} />
                <Textarea label="Findings" mt="xs" value={inv.findings} onChange={(e) => setInv({ ...inv, findings: e.currentTarget.value })} />
                <Select label="Status" mt="xs" data={["open", "completed"]} value={inv.status} onChange={(v) => setInv({ ...inv, status: v ?? "open" })} />
                <Button mt="sm" size="sm" onClick={() => saveInv.mutate()} loading={saveInv.isPending}>Save</Button>
              </>
            ) : (
              <>
                <SimpleGrid cols={2} spacing="xs">
                  <Field label="Methodology" value={investigation.methodology} />
                  <Field label="Status" value={<StatusChip value={investigation.status} />} />
                </SimpleGrid>
                <Field label="Root causes" value={investigation.root_causes} />
                <Group justify="space-between" mt="sm">
                  <Text size="sm" fw={600}>Causes ({data.causes.length})</Text>
                  <Button size="compact-xs" variant="light" onClick={() => setCauseModal(true)}>Add cause</Button>
                </Group>
                {data.causes.map((c: any) => (
                  <Text key={c.id} size="sm">
                    <Badge size="xs" variant="outline">{c.level}</Badge> {c.description}
                  </Text>
                ))}
              </>
            )}
          </Section>
        </Grid.Col>
      </Grid>

      <Section
        title="Corrective actions"
        actions={<Button size="compact-sm" onClick={() => setActionModal(true)}>Raise action</Button>}
      >
        {data.actions.length === 0 ? (
          <Text size="sm" c="dimmed">No actions raised — incidents cannot close with none verified</Text>
        ) : (
          <Table>
            <Table.Tbody>
              {data.actions.map((a: any) => (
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

      {i.lessons_learned && (
        <Section title="Lessons learned">
          <Text size="sm">{i.lessons_learned}</Text>
        </Section>
      )}

      <Modal opened={personModal} onClose={() => setPersonModal(false)} title="Add involved person">
        <PersonSelect label="Person" value={person.person_id} onChange={(v) => setPerson({ ...person, person_id: v })} />
        <Select label="Role" mt="xs" data={["injured", "witness", "involved", "first_aider"]} value={person.role} onChange={(v) => setPerson({ ...person, role: v ?? "involved" })} />
        {person.role === "injured" && (
          <Select label="Injury classification" mt="xs" data={["fatality", "lti", "rwc", "mtc", "fac", "none"]} value={person.injury_classification} onChange={(v) => setPerson({ ...person, injury_classification: v })} />
        )}
        <Button fullWidth mt="md" disabled={!person.person_id} onClick={() => addPerson.mutate()}>Add</Button>
      </Modal>

      <Modal opened={actionModal} onClose={() => setActionModal(false)} title="Raise corrective action">
        <TextInput label="Title" value={action.title} onChange={(e) => setAction({ ...action, title: e.currentTarget.value })} />
        <TextInput label="Due date" type="date" mt="xs" value={action.due_date} onChange={(e) => setAction({ ...action, due_date: e.currentTarget.value })} />
        <Select label="Priority" mt="xs" data={["low", "medium", "high", "critical"]} value={action.priority} onChange={(v) => setAction({ ...action, priority: v ?? "medium" })} />
        <Button fullWidth mt="md" disabled={!action.title || !action.due_date} onClick={() => addAction.mutate()}>Create action</Button>
      </Modal>

      <Modal opened={causeModal} onClose={() => setCauseModal(false)} title="Add cause">
        <Select label="Level" data={["immediate", "underlying", "root"]} value={cause.level} onChange={(v) => setCause({ ...cause, level: v ?? "root" })} />
        <Textarea label="Description" mt="xs" value={cause.description} onChange={(e) => setCause({ ...cause, description: e.currentTarget.value })} />
        <Button fullWidth mt="md" disabled={!cause.description} onClick={() => addCause.mutate()}>Add</Button>
      </Modal>
    </RecordShell>
  );
}
