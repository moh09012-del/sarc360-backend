/** Training matrix — required vs held, computed server-side. */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Alert, Card, Center, Group, Loader, Paper, SimpleGrid, Stack, Table, Text, Title,
} from "@mantine/core";
import { api, qs } from "../../api/client";
import { StatusChip } from "../../components/StatusChip";
import { SiteSelect } from "../../components/selects";

interface MatrixCell {
  course_id: string;
  code: string | null;
  title: string | null;
  status: string;
  expiry_date: string | null;
}

interface MatrixRow {
  person_id: string;
  person_number: string;
  full_name: string;
  job_title: string | null;
  courses: MatrixCell[];
  compliance_pct: number | null;
}

interface MatrixData {
  rows: MatrixRow[];
  summary: {
    compliant: number;
    expiring: number;
    expired: number;
    not_trained: number;
    compliance_pct: number | null;
  };
}

const TILE_LABELS: [keyof MatrixData["summary"], string][] = [
  ["compliant", "Compliant"],
  ["expiring", "Expiring"],
  ["expired", "Expired"],
  ["not_trained", "Not trained"],
];

export default function TrainingMatrix() {
  const [siteId, setSiteId] = useState<string | null>(null);

  const { data, isLoading, error } = useQuery({
    queryKey: ["training-matrix", siteId],
    queryFn: () =>
      api<MatrixData>(`/api/v1/hse/training/matrix${qs({ site_id: siteId ?? undefined })}`),
  });

  // distinct courses across all rows, sorted by code
  const courseMap = new Map<string, string>();
  data?.rows.forEach((r) =>
    r.courses.forEach((c) => courseMap.set(c.course_id, c.code ?? "?")),
  );
  const courses = [...courseMap.entries()].sort((a, b) => a[1].localeCompare(b[1]));

  return (
    <Stack gap="md">
      <Group justify="space-between">
        <Title order={3}>Training Matrix</Title>
        <SiteSelect placeholder="Site" value={siteId} onChange={setSiteId} w={200} />
      </Group>

      {error ? (
        <Alert color="red" title="Failed to load">
          {String((error as Error).message)}
        </Alert>
      ) : isLoading || !data ? (
        <Center py="xl">
          <Loader />
        </Center>
      ) : (
        <>
          <SimpleGrid cols={{ base: 2, sm: 5 }} spacing="sm">
            {TILE_LABELS.map(([key, label]) => (
              <Card p="sm" key={key}>
                <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
                  {label}
                </Text>
                <Text fw={700} fz={26} lh={1} mt={4}>
                  {data.summary[key] ?? 0}
                </Text>
              </Card>
            ))}
            <Card p="sm">
              <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
                Compliance
              </Text>
              <Text fw={700} fz={26} lh={1} mt={4}>
                {data.summary.compliance_pct === null ? "—" : `${data.summary.compliance_pct}%`}
              </Text>
            </Card>
          </SimpleGrid>

          <Paper p="md">
            {data.rows.length === 0 ? (
              <Center py="xl">
                <Text c="dimmed">No active persons match the filter</Text>
              </Center>
            ) : (
              <div className="table-scroll" style={{ overflowX: "auto" }}>
                <Table>
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>Person #</Table.Th>
                      <Table.Th>Name</Table.Th>
                      <Table.Th>Job title</Table.Th>
                      {courses.map(([cid, code]) => (
                        <Table.Th key={cid}>{code}</Table.Th>
                      ))}
                      <Table.Th>%</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {data.rows.map((r) => (
                      <Table.Tr key={r.person_id}>
                        <Table.Td>{r.person_number}</Table.Td>
                        <Table.Td style={{ whiteSpace: "nowrap" }}>{r.full_name}</Table.Td>
                        <Table.Td>{r.job_title ?? "—"}</Table.Td>
                        {courses.map(([cid]) => {
                          const cell = r.courses.find((c) => c.course_id === cid);
                          return (
                            <Table.Td key={cid}>
                              {cell ? <StatusChip value={cell.status} /> : "—"}
                            </Table.Td>
                          );
                        })}
                        <Table.Td>{r.compliance_pct === null ? "—" : `${r.compliance_pct}%`}</Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </div>
            )}
            <Group gap="md" mt="md">
              <Text size="xs" c="dimmed" fw={600}>
                Legend:
              </Text>
              <Group gap={4}>
                <StatusChip value="compliant" />
                <Text size="xs" c="dimmed">valid record held</Text>
              </Group>
              <Group gap={4}>
                <StatusChip value="expiring" />
                <Text size="xs" c="dimmed">expires within 60 days</Text>
              </Group>
              <Group gap={4}>
                <StatusChip value="expired" />
                <Text size="xs" c="dimmed">record expired</Text>
              </Group>
              <Group gap={4}>
                <StatusChip value="not_trained" />
                <Text size="xs" c="dimmed">no record</Text>
              </Group>
              <Text size="xs" c="dimmed">— = not required</Text>
            </Group>
          </Paper>
        </>
      )}
    </Stack>
  );
}
