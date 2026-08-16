/**
 * PHEHSE 360 — HSE dashboard. All numbers come from the backend KPI engine;
 * nothing is computed (or invented) client-side.
 */
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Alert, Badge, Card, Center, Grid, Group, Loader, Paper, Select, SimpleGrid,
  Stack, Table, Text, Title,
} from "@mantine/core";
import {
  Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api, qs } from "../api/client";
import { StatusChip } from "../components/StatusChip";

// Validated categorical palette (dataviz reference instance, light mode)
const C1 = "#2a78d6"; // recordable
const C2 = "#eb6834"; // near miss
const C3 = "#1baf7a"; // other
const STATUS = { good: "#0ca30c", warning: "#fab219", serious: "#ec835a", critical: "#d03b3b" };
const INK_MUTED = "#898781";

interface KPI {
  code: string; name: string; unit: string | null; category: string;
  direction: string; target: number | null; value: number | null; status: string;
}
interface DashboardData {
  kpis: KPI[];
  incident_trend: { month: string; recordable: number; near_miss: number; other: number }[];
  actions_summary: Record<string, number> & { overdue?: number };
  observation_breakdown: Record<string, number>;
  open_permits: { id: string; permit_number: string; title: string; type_name: string; valid_to: string | null }[];
  recent_incidents: { id: string; incident_number: string; title: string; category_name: string; severity: number; status: string; occurred_at: string }[];
}

function KpiTile({ k }: { k: KPI }) {
  const statusColor =
    k.status === "on_target" ? STATUS.good : k.status === "off_target" ? STATUS.critical : undefined;
  return (
    <Card p="sm">
      <Text size="xs" c="dimmed" tt="uppercase" fw={600} lineClamp={1}>
        {k.name}
      </Text>
      <Group align="baseline" gap={6} mt={4}>
        <Text fw={700} fz={26} lh={1}>
          {k.value === null ? "—" : k.value}
        </Text>
        {k.unit && (
          <Text size="xs" c="dimmed">
            {k.unit}
          </Text>
        )}
      </Group>
      <Group gap={4} mt={4}>
        {k.status === "on_target" && (
          <Text size="xs" style={{ color: statusColor }}>
            ✓ on target{k.target !== null ? ` (${k.target})` : ""}
          </Text>
        )}
        {k.status === "off_target" && (
          <Text size="xs" style={{ color: statusColor }}>
            ✗ target {k.target}
          </Text>
        )}
        {k.status === "no_data" && (
          <Text size="xs" c="dimmed">
            no data yet
          </Text>
        )}
        <Badge size="xs" variant="outline" color="gray">
          {k.category}
        </Badge>
      </Group>
    </Card>
  );
}

export default function Dashboard() {
  const navigate = useNavigate();
  const [siteId, setSiteId] = useState<string | null>(null);
  const [range, setRange] = useState<string | null>("ytd");

  const now = new Date();
  const from =
    range === "30d"
      ? new Date(now.getTime() - 30 * 86400_000)
      : range === "90d"
        ? new Date(now.getTime() - 90 * 86400_000)
        : range === "12m"
          ? new Date(now.getFullYear() - 1, now.getMonth(), 1)
          : new Date(now.getFullYear(), 0, 1);

  const { data: sites } = useQuery({
    queryKey: ["sites-options"],
    queryFn: () =>
      api<{ items: { id: string; name: string }[] }>("/api/v1/hse/sites?page_size=100"),
  });

  const params = {
    date_from: from.toISOString().slice(0, 10),
    date_to: now.toISOString().slice(0, 10),
    site_id: siteId ?? undefined,
  };
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard", params],
    queryFn: () => api<DashboardData>(`/api/v1/hse/dashboard${qs(params)}`),
  });

  if (error)
    return (
      <Alert color="red" title="Dashboard failed to load">
        {String((error as Error).message)}
      </Alert>
    );
  if (isLoading || !data)
    return (
      <Center py="xl">
        <Loader />
      </Center>
    );

  const lagging = data.kpis.filter((k) => k.category === "lagging");
  const leading = data.kpis.filter((k) => k.category === "leading");
  const obsData = Object.entries(data.observation_breakdown).map(([k, v]) => ({
    type: k.replace(/_/g, " "),
    count: v,
  }));

  return (
    <Stack gap="md">
      <Group justify="space-between" wrap="wrap">
        <Title order={3}>HSE Dashboard</Title>
        <Group gap="sm">
          <Select
            data={[
              { value: "30d", label: "Last 30 days" },
              { value: "90d", label: "Last 90 days" },
              { value: "ytd", label: "Year to date" },
              { value: "12m", label: "Last 12 months" },
            ]}
            value={range}
            onChange={setRange}
            w={150}
            size="sm"
            allowDeselect={false}
          />
          <Select
            placeholder="All sites"
            data={(sites?.items ?? []).map((s) => ({ value: s.id, label: s.name }))}
            value={siteId}
            onChange={setSiteId}
            clearable
            w={200}
            size="sm"
          />
        </Group>
      </Group>

      <div>
        <Text size="sm" fw={600} c="dimmed" mb={6}>
          Lagging indicators
        </Text>
        <SimpleGrid cols={{ base: 2, sm: 3, lg: 5 }} spacing="sm">
          {lagging.map((k) => (
            <KpiTile key={k.code} k={k} />
          ))}
        </SimpleGrid>
      </div>
      <div>
        <Text size="sm" fw={600} c="dimmed" mb={6}>
          Leading indicators
        </Text>
        <SimpleGrid cols={{ base: 2, sm: 3, lg: 5 }} spacing="sm">
          {leading.map((k) => (
            <KpiTile key={k.code} k={k} />
          ))}
        </SimpleGrid>
      </div>

      <Grid>
        <Grid.Col span={{ base: 12, lg: 7 }}>
          <Paper p="md" h="100%">
            <Text fw={600} mb="xs">
              Incidents — last 12 months
            </Text>
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={data.incident_trend} barGap={2}>
                <CartesianGrid strokeDasharray="3 3" stroke="#eceae6" vertical={false} />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: INK_MUTED }} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: INK_MUTED }} tickLine={false} axisLine={false} width={28} />
                <Tooltip cursor={{ fill: "#f0efec" }} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="recordable" name="Recordable" stackId="a" fill={C1} />
                <Bar dataKey="near_miss" name="Near miss" stackId="a" fill={C2} />
                <Bar dataKey="other" name="Other" stackId="a" fill={C3} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </Paper>
        </Grid.Col>
        <Grid.Col span={{ base: 12, lg: 5 }}>
          <Paper p="md" h="100%">
            <Text fw={600} mb="xs">
              Observations by type
            </Text>
            {obsData.length === 0 ? (
              <Center py="lg">
                <Text c="dimmed" size="sm">
                  No observations in this period
                </Text>
              </Center>
            ) : (
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={obsData} layout="vertical" barSize={18}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#eceae6" horizontal={false} />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: INK_MUTED }} tickLine={false} />
                  <YAxis type="category" dataKey="type" width={120} tick={{ fontSize: 11, fill: INK_MUTED }} tickLine={false} axisLine={false} />
                  <Tooltip cursor={{ fill: "#f0efec" }} />
                  <Bar dataKey="count" name="Observations" fill={C1} radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </Paper>
        </Grid.Col>
      </Grid>

      <Grid>
        <Grid.Col span={{ base: 12, lg: 6 }}>
          <Paper p="md">
            <Group justify="space-between" mb="xs">
              <Text fw={600}>Open permits</Text>
              <Link to="/permits" style={{ fontSize: 13 }}>
                View all
              </Link>
            </Group>
            {data.open_permits.length === 0 ? (
              <Text c="dimmed" size="sm">
                No live permits
              </Text>
            ) : (
              <Table highlightOnHover>
                <Table.Tbody>
                  {data.open_permits.map((p) => (
                    <Table.Tr
                      key={p.id}
                      style={{ cursor: "pointer" }}
                      onClick={() => navigate(`/permits/${p.id}`)}
                    >
                      <Table.Td width={110}>
                        <Text size="sm" fw={600}>
                          {p.permit_number}
                        </Text>
                      </Table.Td>
                      <Table.Td>
                        <Text size="sm" lineClamp={1}>
                          {p.title}
                        </Text>
                        <Text size="xs" c="dimmed">
                          {p.type_name}
                          {p.valid_to ? ` · until ${new Date(p.valid_to).toLocaleString()}` : ""}
                        </Text>
                      </Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            )}
          </Paper>
        </Grid.Col>
        <Grid.Col span={{ base: 12, lg: 6 }}>
          <Paper p="md">
            <Group justify="space-between" mb="xs">
              <Text fw={600}>Recent incidents</Text>
              <Link to="/incidents" style={{ fontSize: 13 }}>
                View all
              </Link>
            </Group>
            {data.recent_incidents.length === 0 ? (
              <Text c="dimmed" size="sm">
                No incidents recorded
              </Text>
            ) : (
              <Table highlightOnHover>
                <Table.Tbody>
                  {data.recent_incidents.map((i) => (
                    <Table.Tr
                      key={i.id}
                      style={{ cursor: "pointer" }}
                      onClick={() => navigate(`/incidents/${i.id}`)}
                    >
                      <Table.Td width={100}>
                        <Text size="sm" fw={600}>
                          {i.incident_number}
                        </Text>
                      </Table.Td>
                      <Table.Td>
                        <Text size="sm" lineClamp={1}>
                          {i.title}
                        </Text>
                        <Text size="xs" c="dimmed">
                          {i.category_name} · {new Date(i.occurred_at).toLocaleDateString()}
                        </Text>
                      </Table.Td>
                      <Table.Td width={110}>
                        <StatusChip value={i.status} />
                      </Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            )}
          </Paper>
        </Grid.Col>
      </Grid>

      <Paper p="md">
        <Group gap="xl">
          <div>
            <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
              Actions
            </Text>
            <Group gap="md" mt={4}>
              {Object.entries(data.actions_summary).map(([k, v]) => (
                <Group key={k} gap={6}>
                  <Text fw={700} fz={20} style={k === "overdue" && v ? { color: STATUS.critical } : undefined}>
                    {v}
                  </Text>
                  <Text size="sm" c="dimmed">
                    {k.replace(/_/g, " ")}
                  </Text>
                </Group>
              ))}
            </Group>
          </div>
          <Link to="/actions" style={{ fontSize: 13, marginLeft: "auto" }}>
            Open action tracker
          </Link>
        </Group>
      </Paper>
    </Stack>
  );
}
