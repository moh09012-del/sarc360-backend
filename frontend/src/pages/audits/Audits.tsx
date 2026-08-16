/** Audit programme list + plan-new modal. */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button, Group, Modal, Select, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { EntitySelect, SiteSelect, useOptions } from "../../components/selects";

interface AuditRow {
  id: string;
  audit_number: string;
  title: string;
  audit_type: string;
  site_id: string | null;
  planned_date: string | null;
  score_pct: number | string | null;
  status: string;
}

const STATUSES = ["planned", "in_progress", "reporting", "closed", "cancelled"];
const AUDIT_TYPES = ["internal", "external", "contractor", "system"];

export default function Audits() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const sites = useOptions("/api/v1/hse/sites");
  const siteName = (id: string | null) => sites.data?.find((o) => o.value === id)?.label ?? "—";
  const [status, setStatus] = useState<string | null>(null);
  const [modal, setModal] = useState(false);
  const [f, setF] = useState({
    title: "",
    audit_type: "internal" as string | null,
    site_id: null as string | null,
    standard_id: null as string | null,
    planned_date: "",
  });

  const create = useMutation({
    mutationFn: () =>
      api<AuditRow>("/api/v1/hse/audits", {
        method: "POST",
        json: {
          title: f.title,
          audit_type: f.audit_type ?? "internal",
          site_id: f.site_id || undefined,
          standard_id: f.standard_id || undefined,
          planned_date: f.planned_date || undefined,
        },
      }),
    onSuccess: (res) => {
      notifications.show({ message: `Audit ${res.audit_number} planned`, color: "teal" });
      setModal(false);
      setF({ title: "", audit_type: "internal", site_id: null, standard_id: null, planned_date: "" });
      qc.invalidateQueries({ queryKey: ["/api/v1/hse/audits"] });
      navigate(`/audits/${res.id}`);
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <>
      <ListPage<AuditRow>
        title="Audits"
        endpoint="/api/v1/hse/audits"
        extraParams={{ status: status ?? undefined }}
        actions={<NewButton label="Audit" onClick={() => setModal(true)} />}
        onRowClick={(r) => navigate(`/audits/${r.id}`)}
        filters={
          <Select placeholder="Status" data={STATUSES} value={status} onChange={setStatus} clearable w={150} />
        }
        columns={[
          { key: "audit_number", label: "Audit #" },
          { key: "title", label: "Title" },
          { key: "audit_type", label: "Type" },
          { key: "site_id", label: "Site", render: (r) => siteName(r.site_id) },
          { key: "planned_date", label: "Planned", render: (r) => r.planned_date ?? "—" },
          { key: "score_pct", label: "Score", render: (r) => (r.score_pct == null ? "—" : `${r.score_pct}%`) },
          { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
        ]}
        emptyLabel="No audits planned yet"
      />

      <Modal opened={modal} onClose={() => setModal(false)} title="Plan audit">
        <TextInput
          label="Title"
          required
          value={f.title}
          onChange={(e) => setF({ ...f, title: e.currentTarget.value })}
        />
        <Select
          label="Audit type"
          mt="xs"
          data={AUDIT_TYPES}
          value={f.audit_type}
          onChange={(v) => setF({ ...f, audit_type: v ?? "internal" })}
        />
        <Group grow mt="xs">
          <SiteSelect label="Site" value={f.site_id} onChange={(v) => setF({ ...f, site_id: v })} />
          <EntitySelect
            endpoint="/api/v1/hse/compliance-standards"
            label="Standard"
            value={f.standard_id}
            onChange={(v) => setF({ ...f, standard_id: v })}
          />
        </Group>
        <TextInput
          label="Planned date"
          type="date"
          mt="xs"
          value={f.planned_date}
          onChange={(e) => setF({ ...f, planned_date: e.currentTarget.value })}
        />
        <Button fullWidth mt="md" disabled={!f.title} loading={create.isPending} onClick={() => create.mutate()}>
          Plan audit
        </Button>
      </Modal>
    </>
  );
}
