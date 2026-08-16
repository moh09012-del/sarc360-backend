import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { Button, Modal, Select, Stack, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { EntitySelect, SiteSelect } from "../../components/selects";

interface Row {
  id: string; audit_number: string; title: string; audit_type: string;
  planned_date: string | null; score_pct: string | null; status: string;
}

export default function Audits() {
  const navigate = useNavigate();
  const [status, setStatus] = useState<string | null>(null);
  const [modal, setModal] = useState(false);
  const [f, setF] = useState<Record<string, string | null>>({
    title: "", audit_type: "internal", standard_id: null, site_id: null, planned_date: "",
  });
  const set = (k: string, v: string | null) => setF((x) => ({ ...x, [k]: v }));

  const create = useMutation({
    mutationFn: () =>
      api<{ id: string }>("/api/v1/hse/audits", {
        method: "POST",
        json: Object.fromEntries(Object.entries(f).filter(([, v]) => v)),
      }),
    onSuccess: (r) => navigate(`/audits/${r.id}`),
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <>
      <ListPage<Row>
        title="Audits"
        endpoint="/api/v1/hse/audits"
        extraParams={{ status: status ?? undefined }}
        actions={<NewButton label="Audit" onClick={() => setModal(true)} />}
        onRowClick={(r) => navigate(`/audits/${r.id}`)}
        filters={
          <Select placeholder="Status" data={["planned", "in_progress", "reporting", "closed", "cancelled"]} value={status} onChange={setStatus} clearable w={150} />
        }
        columns={[
          { key: "audit_number", label: "Audit #" },
          { key: "title", label: "Title" },
          { key: "audit_type", label: "Type" },
          { key: "planned_date", label: "Planned" },
          { key: "score_pct", label: "Score %", render: (r) => r.score_pct ?? "—" },
          { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
        ]}
        emptyLabel="No audits planned"
      />
      <Modal opened={modal} onClose={() => setModal(false)} title="Plan audit">
        <Stack gap="sm">
          <TextInput label="Title" required value={f.title ?? ""} onChange={(e) => set("title", e.currentTarget.value)} />
          <Select label="Type" data={["internal", "external", "contractor", "system"]} value={f.audit_type} onChange={(v) => set("audit_type", v)} />
          <EntitySelect label="Standard" endpoint="/api/v1/hse/compliance-standards" value={f.standard_id} onChange={(v) => set("standard_id", v)} />
          <SiteSelect label="Site" value={f.site_id} onChange={(v) => set("site_id", v)} />
          <TextInput label="Planned date" type="date" value={f.planned_date ?? ""} onChange={(e) => set("planned_date", e.currentTarget.value)} />
          <Button disabled={!f.title} loading={create.isPending} onClick={() => create.mutate()}>
            Create
          </Button>
        </Stack>
      </Modal>
    </>
  );
}
