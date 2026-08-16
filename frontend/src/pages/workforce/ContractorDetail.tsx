/** Contractor 360 — profile, prequalification, periodic evaluations. */
import { useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert, Button, Center, Loader, Modal, NumberInput, Select, SimpleGrid, Table, Text, Textarea,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { Field, RecordShell, Section } from "../../components/RecordShell";
import { StatusChip } from "../../components/StatusChip";

export default function ContractorDetail() {
  const { id } = useParams();
  const qc = useQueryClient();
  const [modal, setModal] = useState(false);
  const [year, setYear] = useState<number | string>(new Date().getFullYear());
  const [quarter, setQuarter] = useState<string | null>(null);
  const [safety, setSafety] = useState<number | string>("");
  const [overall, setOverall] = useState<number | string>("");
  const [comments, setComments] = useState("");

  const { data, isLoading, error } = useQuery({
    queryKey: ["contractor", id],
    queryFn: () => api<any>(`/api/v1/hse/contractors/${id}`),
  });
  const { data: evals } = useQuery({
    queryKey: ["contractor-evaluations", id],
    queryFn: () => api<any[]>(`/api/v1/hse/contractors/${id}/evaluations`),
  });

  const addEval = useMutation({
    mutationFn: () =>
      api(`/api/v1/hse/contractors/${id}/evaluations`, {
        method: "POST",
        json: {
          contractor_id: id,
          period_year: Number(year),
          period_quarter: quarter ? Number(quarter) : undefined,
          safety_score: Number(safety),
          overall_score: Number(overall),
          comments: comments || undefined,
        },
      }),
    onSuccess: () => {
      notifications.show({ message: "Evaluation recorded", color: "teal" });
      setModal(false);
      setQuarter(null); setSafety(""); setOverall(""); setComments("");
      qc.invalidateQueries({ queryKey: ["contractor", id] });
      qc.invalidateQueries({ queryKey: ["contractor-evaluations", id] });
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

  return (
    <RecordShell
      refLabel={data.code}
      title={data.name}
      status={data.status}
      backTo="/contractors"
      backLabel="Contractors"
    >
      <Section title="Profile">
        <SimpleGrid cols={{ base: 2, md: 4 }} spacing="sm">
          <Field label="CR number" value={data.cr_number} />
          <Field label="Contact" value={data.contact_name} />
          <Field label="Phone" value={data.contact_phone} />
          <Field label="Email" value={data.contact_email} />
          <Field
            label="Prequalification"
            value={<StatusChip value={data.prequalification_status} />}
          />
          <Field label="Prequal. expiry" value={data.prequalification_expiry} />
          <Field label="Insurance expiry" value={data.insurance_expiry} />
          <Field label="Performance score" value={data.performance_score} />
        </SimpleGrid>
        {data.scope_of_work && (
          <Text size="sm" mt="sm" style={{ whiteSpace: "pre-wrap" }}>
            {data.scope_of_work}
          </Text>
        )}
      </Section>

      <Section
        title="Evaluations"
        actions={<Button size="compact-sm" onClick={() => setModal(true)}>Add evaluation</Button>}
      >
        {!evals || evals.length === 0 ? (
          <Text size="sm" c="dimmed">No evaluations recorded</Text>
        ) : (
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Period</Table.Th>
                <Table.Th>Safety</Table.Th>
                <Table.Th>Overall</Table.Th>
                <Table.Th>Comments</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {evals.map((e) => (
                <Table.Tr key={e.id}>
                  <Table.Td>
                    {e.period_year}{e.period_quarter ? ` Q${e.period_quarter}` : ""}
                  </Table.Td>
                  <Table.Td>{e.safety_score}</Table.Td>
                  <Table.Td>{e.overall_score}</Table.Td>
                  <Table.Td>{e.comments ?? "—"}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Section>

      <Modal opened={modal} onClose={() => setModal(false)} title="Add evaluation">
        <NumberInput label="Year" required min={2000} max={2100} value={year} onChange={setYear} />
        <Select
          label="Quarter"
          mt="xs"
          data={["1", "2", "3", "4"]}
          value={quarter}
          onChange={setQuarter}
          clearable
        />
        <NumberInput
          label="Safety score (0–100)"
          required
          mt="xs"
          min={0}
          max={100}
          value={safety}
          onChange={setSafety}
        />
        <NumberInput
          label="Overall score (0–100)"
          required
          mt="xs"
          min={0}
          max={100}
          value={overall}
          onChange={setOverall}
        />
        <Textarea
          label="Comments"
          mt="xs"
          value={comments}
          onChange={(e) => setComments(e.currentTarget.value)}
        />
        <Button
          fullWidth
          mt="md"
          disabled={year === "" || safety === "" || overall === ""}
          loading={addEval.isPending}
          onClick={() => addEval.mutate()}
        >
          Record
        </Button>
      </Modal>
    </RecordShell>
  );
}
