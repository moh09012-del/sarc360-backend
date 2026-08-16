/** Live management review data pack — auto-consolidated, printable. */
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, Center, Grid, Group, Loader, SimpleGrid, Table, Text } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { Field, RecordShell, Section } from "../../components/RecordShell";
import { StatusChip } from "../../components/StatusChip";

export default function ManagementReviewPack() {
  const { id } = useParams();
  const qc = useQueryClient();
  const { data, isLoading, error } = useQuery({
    queryKey: ["mrv-pack", id],
    queryFn: () => api<any>(`/api/v1/hse/management-reviews/${id}/pack`),
  });
  const transition = useMutation({
    mutationFn: (action: string) =>
      api(`/api/v1/hse/management-reviews/${id}/transitions/${action}`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["mrv-pack", id] }),
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  if (error) return <Alert color="red">{String((error as Error).message)}</Alert>;
  if (isLoading || !data)
    return (
      <Center py="xl">
        <Loader />
      </Center>
    );

  const r = data.review;

  return (
    <RecordShell
      refLabel={r.review_number}
      title={r.title}
      status={r.status}
      backTo="/management-reviews"
      backLabel="Management Reviews"
      actions={
        <>
          <Button size="sm" variant="light" className="no-print" onClick={() => window.print()}>
            Print / Export
          </Button>
          {r.status === "draft" && (
            <Button size="sm" onClick={() => transition.mutate("hold")}>Mark as held</Button>
          )}
          {r.status === "held" && (
            <Button size="sm" color="green" onClick={() => transition.mutate("close")}>Close review</Button>
          )}
        </>
      }
    >
      <Text size="sm" c="dimmed">
        Reporting period {r.period_start} → {r.period_end}. All figures computed live from
        operational data.
      </Text>

      <Section title="KPI summary">
        <div className="table-scroll">
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>KPI</Table.Th>
                <Table.Th>Value</Table.Th>
                <Table.Th>Target</Table.Th>
                <Table.Th>Category</Table.Th>
                <Table.Th>Status</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.kpis.map((k: any) => (
                <Table.Tr key={k.code}>
                  <Table.Td>{k.name}</Table.Td>
                  <Table.Td>{k.value ?? "—"} {k.unit ?? ""}</Table.Td>
                  <Table.Td>{k.target ?? "—"}</Table.Td>
                  <Table.Td>{k.category}</Table.Td>
                  <Table.Td><StatusChip value={k.status === "on_target" ? "compliant" : k.status === "off_target" ? "non_compliant" : "not_evaluated"} /></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </div>
      </Section>

      <Grid>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Section title="Incidents by category">
            {Object.keys(data.incidents_by_category).length === 0 ? (
              <Text size="sm" c="dimmed">No incidents in period</Text>
            ) : (
              <Table>
                <Table.Tbody>
                  {Object.entries(data.incidents_by_category).map(([k, v]) => (
                    <Table.Tr key={k}>
                      <Table.Td>{k}</Table.Td>
                      <Table.Td>{String(v)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            )}
          </Section>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Section title="Top open risks">
            <Table>
              <Table.Tbody>
                {data.top_risks.map((risk: any) => (
                  <Table.Tr key={risk.id}>
                    <Table.Td>{risk.risk_number}</Table.Td>
                    <Table.Td>{risk.title.slice(0, 50)}</Table.Td>
                    <Table.Td>{risk.residual_score ?? risk.initial_score}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Section>
        </Grid.Col>
      </Grid>

      <Section title={`Overdue actions (${data.overdue_actions.length})`}>
        {data.overdue_actions.length === 0 ? (
          <Text size="sm" c="dimmed">None — good standing</Text>
        ) : (
          <Table>
            <Table.Tbody>
              {data.overdue_actions.map((a: any) => (
                <Table.Tr key={a.id}>
                  <Table.Td>{a.action_number}</Table.Td>
                  <Table.Td>{a.title.slice(0, 60)}</Table.Td>
                  <Table.Td style={{ color: "#d03b3b", fontWeight: 600 }}>{a.due_date}</Table.Td>
                  <Table.Td>{a.priority}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Section>

      <Grid>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Section title="Audits">
            <SimpleGrid cols={2} spacing="xs">
              {Object.entries(data.audit_summary.by_status).map(([k, v]) => (
                <Field key={k} label={k} value={String(v)} />
              ))}
              <Field label="Open findings" value={String(data.audit_summary.open_findings)} />
            </SimpleGrid>
          </Section>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Section title="Contractor performance">
            {data.contractor_performance.length === 0 ? (
              <Text size="sm" c="dimmed">No evaluations yet</Text>
            ) : (
              data.contractor_performance.map((c: any) => (
                <Group key={c.name} justify="space-between">
                  <Text size="sm">{c.name}</Text>
                  <Text size="sm" fw={600}>{c.score}</Text>
                </Group>
              ))
            )}
          </Section>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 4 }}>
          <Section title="Waste (period totals)">
            {Object.keys(data.waste_totals).length === 0 ? (
              <Text size="sm" c="dimmed">No waste records</Text>
            ) : (
              Object.entries(data.waste_totals).map(([k, v]) => (
                <Group key={k} justify="space-between">
                  <Text size="sm">{k}</Text>
                  <Text size="sm" fw={600}>{String(v)} kg</Text>
                </Group>
              ))
            )}
          </Section>
        </Grid.Col>
      </Grid>
    </RecordShell>
  );
}
