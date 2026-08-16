/** Audit runner: checklist planning → fieldwork results → findings → close. */
import { useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert, Button, Center, Group, Loader, Modal, Select, SimpleGrid, Table,
  Text, Textarea, TextInput,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { Field, RecordShell, Section } from "../../components/RecordShell";
import { StatusChip } from "../../components/StatusChip";

interface ChecklistRow {
  item_no: number;
  requirement: string;
  clause_ref?: string;
}

export default function AuditDetail() {
  const { id } = useParams();
  const qc = useQueryClient();
  const [editorRows, setEditorRows] = useState<ChecklistRow[] | null>(null);
  const [findingModal, setFindingModal] = useState(false);
  const [finding, setFinding] = useState({ classification: "nc_minor", severity: "medium", description: "", requirement_ref: "" });

  const { data, isLoading, error } = useQuery({
    queryKey: ["audit", id],
    queryFn: () => api<any>(`/api/v1/hse/audits/${id}`),
  });
  const { data: findings } = useQuery({
    queryKey: ["audit-findings", id],
    queryFn: () => api<any>(`/api/v1/hse/findings?source_type=audit&source_id=${id}&page_size=50`),
  });
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["audit", id] });
    qc.invalidateQueries({ queryKey: ["audit-findings", id] });
  };
  const err = (e: unknown) => notifications.show({ message: (e as Error).message, color: "red", autoClose: 8000 });

  const transition = useMutation({
    mutationFn: (action: string) =>
      api(`/api/v1/hse/audits/${id}/transitions/${action}`, { method: "POST", json: {} }),
    onSuccess: refresh,
    onError: err,
  });
  const saveChecklist = useMutation({
    mutationFn: (rows: ChecklistRow[]) =>
      api(`/api/v1/hse/audits/${id}/checklist`, { method: "PUT", json: rows }),
    onSuccess: () => { setEditorRows(null); refresh(); },
    onError: err,
  });
  const setResult = useMutation({
    mutationFn: ({ itemId, result }: { itemId: string; result: string }) =>
      api(`/api/v1/hse/audits/${id}/checklist/${itemId}`, { method: "PATCH", json: { result } }),
    onSuccess: refresh,
    onError: err,
  });
  const raiseFinding = useMutation({
    mutationFn: () => api(`/api/v1/hse/audits/${id}/findings`, { method: "POST", json: finding }),
    onSuccess: () => { setFindingModal(false); refresh(); },
    onError: err,
  });

  if (error) return <Alert color="red">{String((error as Error).message)}</Alert>;
  if (isLoading || !data)
    return (
      <Center py="xl">
        <Loader />
      </Center>
    );

  const checklist = data.checklist ?? [];

  return (
    <RecordShell
      refLabel={data.audit_number}
      title={data.title}
      status={data.status}
      backTo="/audits"
      backLabel="Audits"
      actions={
        <>
          {data.status === "planned" && (
            <Button size="sm" onClick={() => transition.mutate("start")}>Start fieldwork</Button>
          )}
          {data.status === "in_progress" && (
            <Button size="sm" onClick={() => transition.mutate("report")}>Compute score & report</Button>
          )}
          {data.status === "reporting" && (
            <Button size="sm" color="green" onClick={() => transition.mutate("close")}>Close audit</Button>
          )}
        </>
      }
    >
      <Section title="Details">
        <SimpleGrid cols={{ base: 2, md: 4 }} spacing="sm">
          <Field label="Type" value={data.audit_type} />
          <Field label="Planned" value={data.planned_date} />
          <Field label="Performed" value={data.performed_date} />
          <Field label="Score" value={data.score_pct ? `${data.score_pct}%` : "—"} />
        </SimpleGrid>
      </Section>

      <Section
        title={`Checklist (${checklist.length})`}
        actions={
          data.status === "planned" && (
            <Button size="compact-sm" onClick={() => setEditorRows(
              checklist.length
                ? checklist.map((c: any) => ({ item_no: c.item_no, requirement: c.requirement, clause_ref: c.clause_ref ?? "" }))
                : [{ item_no: 1, requirement: "", clause_ref: "" }],
            )}>
              Edit checklist
            </Button>
          )
        }
      >
        {editorRows ? (
          <>
            {editorRows.map((row, i) => (
              <Group key={i} gap="xs" mb="xs" wrap="nowrap">
                <TextInput w={70} value={row.item_no} readOnly />
                <TextInput
                  style={{ flex: 1 }}
                  placeholder="Requirement"
                  value={row.requirement}
                  onChange={(e) => {
                    const v = e.currentTarget.value;
                    setEditorRows((r) => r!.map((x, j) => (j === i ? { ...x, requirement: v } : x)));
                  }}
                />
                <TextInput
                  w={110}
                  placeholder="Clause"
                  value={row.clause_ref}
                  onChange={(e) => {
                    const v = e.currentTarget.value;
                    setEditorRows((r) => r!.map((x, j) => (j === i ? { ...x, clause_ref: v } : x)));
                  }}
                />
                <Button size="compact-xs" color="red" variant="subtle"
                        onClick={() => setEditorRows((r) => r!.filter((_, j) => j !== i).map((x, j) => ({ ...x, item_no: j + 1 })))}>
                  ✕
                </Button>
              </Group>
            ))}
            <Group>
              <Button size="compact-sm" variant="light"
                      onClick={() => setEditorRows((r) => [...r!, { item_no: r!.length + 1, requirement: "", clause_ref: "" }])}>
                + Add item
              </Button>
              <Button size="compact-sm"
                      onClick={() => saveChecklist.mutate(editorRows.filter((r) => r.requirement).map((r) => ({ ...r, clause_ref: r.clause_ref || undefined })))}>
                Save checklist
              </Button>
              <Button size="compact-sm" variant="subtle" onClick={() => setEditorRows(null)}>Cancel</Button>
            </Group>
          </>
        ) : checklist.length === 0 ? (
          <Text size="sm" c="dimmed">No checklist yet — add items while the audit is planned</Text>
        ) : (
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>#</Table.Th>
                <Table.Th>Requirement</Table.Th>
                <Table.Th>Clause</Table.Th>
                <Table.Th>Result</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {checklist.map((item: any) => (
                <Table.Tr key={item.id}>
                  <Table.Td>{item.item_no}</Table.Td>
                  <Table.Td>{item.requirement}</Table.Td>
                  <Table.Td>{item.clause_ref}</Table.Td>
                  <Table.Td w={170}>
                    {data.status === "in_progress" ? (
                      <Select
                        size="xs"
                        data={["pending", "conform", "nc_major", "nc_minor", "observation", "na"]}
                        value={item.result}
                        onChange={(v) => v && setResult.mutate({ itemId: item.id, result: v })}
                        allowDeselect={false}
                      />
                    ) : (
                      <StatusChip value={item.result} />
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Section>

      <Section
        title={`Findings (${findings?.items?.length ?? 0})`}
        actions={
          ["in_progress", "reporting"].includes(data.status) && (
            <Button size="compact-sm" onClick={() => setFindingModal(true)}>Raise finding</Button>
          )
        }
      >
        {!findings?.items?.length ? (
          <Text size="sm" c="dimmed">No findings</Text>
        ) : (
          <Table>
            <Table.Tbody>
              {findings.items.map((f: any) => (
                <Table.Tr key={f.id}>
                  <Table.Td>{f.finding_number}</Table.Td>
                  <Table.Td><StatusChip value={f.classification} /></Table.Td>
                  <Table.Td>{f.description?.slice(0, 80)}</Table.Td>
                  <Table.Td><StatusChip value={f.status} /></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Section>

      <Modal opened={findingModal} onClose={() => setFindingModal(false)} title="Raise audit finding">
        <Select label="Classification" data={["nc_major", "nc_minor", "observation", "ofi"]} value={finding.classification} onChange={(v) => setFinding({ ...finding, classification: v ?? "nc_minor" })} />
        <Select label="Severity" mt="xs" data={["low", "medium", "high", "critical"]} value={finding.severity} onChange={(v) => setFinding({ ...finding, severity: v ?? "medium" })} />
        <Textarea label="Description" mt="xs" value={finding.description} onChange={(e) => setFinding({ ...finding, description: e.currentTarget.value })} />
        <TextInput label="Clause / requirement ref" mt="xs" value={finding.requirement_ref} onChange={(e) => setFinding({ ...finding, requirement_ref: e.currentTarget.value })} />
        <Button fullWidth mt="md" disabled={finding.description.length < 3} onClick={() => raiseFinding.mutate()}>
          Create finding
        </Button>
      </Modal>
    </RecordShell>
  );
}
