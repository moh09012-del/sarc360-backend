/** Person 360 — profile, training, PPE, permits, incidents, open actions. */
import { useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert, Badge, Button, Center, Loader, Modal, Select, SimpleGrid, Table, Text, TextInput,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { Field, RecordShell, Section } from "../../components/RecordShell";
import { StatusChip } from "../../components/StatusChip";
import { CourseSelect, useOptions } from "../../components/selects";

export default function PersonDetail() {
  const { id } = useParams();
  const qc = useQueryClient();
  const [trainModal, setTrainModal] = useState(false);
  const [rec, setRec] = useState<{ course_id: string | null; completed_date: string; result: string }>({
    course_id: null,
    completed_date: "",
    result: "passed",
  });

  const { data, isLoading, error } = useQuery({
    queryKey: ["person", id],
    queryFn: () => api<any>(`/api/v1/hse/persons/${id}/full`),
  });
  const { data: siteOpts } = useOptions("/api/v1/hse/sites");

  const addRecord = useMutation({
    mutationFn: () =>
      api("/api/v1/hse/training-records", {
        method: "POST",
        json: { person_id: id, ...rec },
      }),
    onSuccess: () => {
      setTrainModal(false);
      setRec({ course_id: null, completed_date: "", result: "passed" });
      qc.invalidateQueries({ queryKey: ["person", id] });
    },
    onError: (e) =>
      notifications.show({ message: (e as Error).message, color: "red", autoClose: 8000 }),
  });

  if (error) return <Alert color="red">{String((error as Error).message)}</Alert>;
  if (isLoading || !data)
    return (
      <Center py="xl">
        <Loader />
      </Center>
    );

  const p = data.person;
  const siteName = p.site_id
    ? siteOpts?.find((s) => s.value === p.site_id)?.label ?? p.site_id
    : null;

  return (
    <RecordShell
      refLabel={p.person_number}
      title={p.full_name}
      status={p.is_active ? "active" : "inactive"}
      backTo="/persons"
      backLabel="Persons"
    >
      <Section title="Profile">
        <SimpleGrid cols={{ base: 2, md: 4 }} spacing="sm">
          <Field label="Job title" value={p.job_title} />
          <Field label="Department" value={p.department} />
          <Field label="Type" value={<Badge size="sm" variant="light">{p.person_type}</Badge>} />
          <Field label="Site" value={siteName} />
          <Field label="Phone" value={p.phone} />
          <Field label="Email" value={p.email} />
          <Field label="Medical fitness expiry" value={p.medical_fitness_expiry} />
        </SimpleGrid>
      </Section>

      <Section
        title="Training records"
        actions={<Button size="compact-sm" onClick={() => setTrainModal(true)}>Add record</Button>}
      >
        {data.training_records.length === 0 ? (
          <Text size="sm" c="dimmed">No training recorded</Text>
        ) : (
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Course</Table.Th>
                <Table.Th>Completed</Table.Th>
                <Table.Th>Expiry</Table.Th>
                <Table.Th>Result</Table.Th>
                <Table.Th>Status</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.training_records.map((t: any) => (
                <Table.Tr key={t.id}>
                  <Table.Td>{t.course_code} — {t.course_title}</Table.Td>
                  <Table.Td>{t.completed_date}</Table.Td>
                  <Table.Td>{t.expiry_date ?? "—"}</Table.Td>
                  <Table.Td>{t.result}</Table.Td>
                  <Table.Td><StatusChip value={t.status} /></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Section>

      <Section title="PPE issued">
        {data.ppe_issues.length === 0 ? (
          <Text size="sm" c="dimmed">No PPE issued</Text>
        ) : (
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Item</Table.Th>
                <Table.Th>Issued</Table.Th>
                <Table.Th>Qty</Table.Th>
                <Table.Th>Replacement due</Table.Th>
                <Table.Th>Status</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.ppe_issues.map((i: any) => (
                <Table.Tr key={i.id}>
                  <Table.Td>{i.item_name}</Table.Td>
                  <Table.Td>{i.issue_date}</Table.Td>
                  <Table.Td>{i.quantity}</Table.Td>
                  <Table.Td>{i.replacement_due ?? "—"}</Table.Td>
                  <Table.Td><StatusChip value={i.status} /></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Section>

      <Section title="Permits">
        {data.permits.length === 0 ? (
          <Text size="sm" c="dimmed">No permit involvement</Text>
        ) : (
          <Table>
            <Table.Tbody>
              {data.permits.map((pm: any) => (
                <Table.Tr key={pm.id}>
                  <Table.Td>{pm.permit_number}</Table.Td>
                  <Table.Td>{pm.title}</Table.Td>
                  <Table.Td><StatusChip value={pm.status} /></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Section>

      <Section title="Incidents involved">
        {data.incidents.length === 0 ? (
          <Text size="sm" c="dimmed">No incident involvement</Text>
        ) : (
          <Table>
            <Table.Tbody>
              {data.incidents.map((inc: any) => (
                <Table.Tr key={inc.id}>
                  <Table.Td>{inc.incident_number}</Table.Td>
                  <Table.Td>{inc.title}</Table.Td>
                  <Table.Td><Badge size="sm" variant="light">{inc.role}</Badge></Table.Td>
                  <Table.Td><StatusChip value={inc.status} /></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Section>

      <Section title="Open actions">
        {data.open_actions.length === 0 ? (
          <Text size="sm" c="dimmed">No open actions</Text>
        ) : (
          <Table>
            <Table.Tbody>
              {data.open_actions.map((a: any) => (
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

      <Modal opened={trainModal} onClose={() => setTrainModal(false)} title="Add training record">
        <CourseSelect
          label="Course"
          value={rec.course_id}
          onChange={(v) => setRec({ ...rec, course_id: v })}
        />
        <TextInput
          label="Completed date"
          type="date"
          mt="xs"
          value={rec.completed_date}
          onChange={(e) => setRec({ ...rec, completed_date: e.currentTarget.value })}
        />
        <Select
          label="Result"
          mt="xs"
          data={["passed", "attended", "failed"]}
          value={rec.result}
          onChange={(v) => setRec({ ...rec, result: v ?? "passed" })}
        />
        <Button
          fullWidth
          mt="md"
          disabled={!rec.course_id || !rec.completed_date}
          loading={addRecord.isPending}
          onClick={() => addRecord.mutate()}
        >
          Add
        </Button>
      </Modal>
    </RecordShell>
  );
}
