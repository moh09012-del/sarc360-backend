/**
 * PHEHSE 360 — generic list page: search + filters + paginated table.
 * Every module list is a configuration of this component.
 */
import { useState, type ReactNode } from "react";
import { useQuery, keepPreviousData } from "@tanstack/react-query";
import {
  Alert, Button, Center, Group, Loader, Pagination, Paper, Table, Text,
  TextInput, Title, Stack,
} from "@mantine/core";
import { api, qs, type Page } from "../api/client";

export interface Column<T> {
  key: string;
  label: string;
  render?: (row: T) => ReactNode;
}

interface ListPageProps<T> {
  title: string;
  endpoint: string;
  columns: Column<T>[];
  filters?: ReactNode;
  extraParams?: Record<string, unknown>;
  actions?: ReactNode;
  onRowClick?: (row: T) => void;
  searchable?: boolean;
  emptyLabel?: string;
}

export function ListPage<T extends { id: string }>(props: ListPageProps<T>) {
  const {
    title, endpoint, columns, filters, extraParams = {}, actions, onRowClick,
    searchable = true, emptyLabel = "No records yet",
  } = props;
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");

  const params = { page, page_size: 20, search: search || undefined, ...extraParams };
  const { data, isLoading, error } = useQuery({
    queryKey: [endpoint, params],
    queryFn: () => api<Page<T>>(`${endpoint}${qs(params)}`),
    placeholderData: keepPreviousData,
  });

  return (
    <Stack gap="md">
      <Group justify="space-between">
        <Title order={3}>{title}</Title>
        <Group>{actions}</Group>
      </Group>
      <Paper p="md">
        <Group mb="sm" gap="sm" wrap="wrap">
          {searchable && (
            <TextInput
              placeholder="Search…"
              value={search}
              onChange={(e) => {
                setSearch(e.currentTarget.value);
                setPage(1);
              }}
              w={240}
            />
          )}
          {filters}
        </Group>
        {error ? (
          <Alert color="red" title="Failed to load">
            {String((error as Error).message)}
          </Alert>
        ) : isLoading ? (
          <Center py="xl">
            <Loader />
          </Center>
        ) : !data || data.items.length === 0 ? (
          <Center py="xl">
            <Text c="dimmed">{emptyLabel}</Text>
          </Center>
        ) : (
          <div className="table-scroll">
            <Table>
              <Table.Thead>
                <Table.Tr>
                  {columns.map((c) => (
                    <Table.Th key={c.key}>{c.label}</Table.Th>
                  ))}
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.items.map((row) => (
                  <Table.Tr
                    key={row.id}
                    style={onRowClick ? { cursor: "pointer" } : undefined}
                    onClick={() => onRowClick?.(row)}
                  >
                    {columns.map((c) => (
                      <Table.Td key={c.key}>
                        {c.render
                          ? c.render(row)
                          : String((row as Record<string, unknown>)[c.key] ?? "")}
                      </Table.Td>
                    ))}
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </div>
        )}
        {data && data.pages > 1 && (
          <Group justify="center" mt="md">
            <Pagination total={data.pages} value={page} onChange={setPage} />
          </Group>
        )}
      </Paper>
    </Stack>
  );
}

export function NewButton({ onClick, label = "New" }: { onClick: () => void; label?: string }) {
  return (
    <Button onClick={onClick} size="sm">
      + {label}
    </Button>
  );
}
