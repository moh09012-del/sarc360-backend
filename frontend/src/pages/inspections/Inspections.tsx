/** Inspections list + schedule-new modal. */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button, Group, Modal, Select, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { EntitySelect, LocationSelect, SiteSelect } from "../../components/selects";

interface InspectionRow {
  id: string;
  inspection_number: string;
  title: string;
  template_name?: string | null;
  site_name?: string | null;
  scheduled_date: string | null;
  score_pct: number | null;
  status: string;
}

const STATUSES = ["scheduled", "in_progress", "completed", "closed", "cancelled"];

export default function Inspections() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [status, setStatus] = useState<string | null>(null);
  const [siteId, setSiteId] = useState<string | null>(null);
  const [modal, setModal] = useState(false);
  const [f, setF] = useState({
    title: "",
    template_id: null as string | null,
    site_id: null as string | null,
    location_id: null as string | null,
    scheduled_date: "",
  });

  const create = useMutation({
    mutationFn: () =>
      api<InspectionRow>("/api/v1/hse/inspections", {
        method: "POST",
        json: {
          title: f.title,
          template_id: f.template_id || undefined,
          site_id: f.site_id || undefined,
          location_id: f.location_id || undefined,
          scheduled_date: f.scheduled_date || undefined,
        },
      }),
    onSuccess: (res) => {
      notifications.show({ message: `Inspection ${res.inspection_number} scheduled`, color: "teal" });
      setModal(false);
      setF({ title: "", template_id: null, site_id: null, location_id: null, scheduled_date: "" });
      qc.invalidateQueries({ queryKey: ["/api/v1/hse/inspections"] });
      navigate(`/inspections/${res.id}`);
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <>
      <ListPage<InspectionRow>
        title="Inspections"
        endpoint="/api/v1/hse/inspections"
        extraParams={{ status: status ?? undefined, site_id: siteId ?? undefined }}
        actions={<NewButton label="Inspection" onClick={() => setModal(true)} />}
        onRowClick={(r) => navigate(`/inspections/${r.id}`)}
        filters={
          <>
            <Select placeholder="Status" data={STATUSES} value={status} onChange={setStatus} clearable w={150} />
            <SiteSelect placeholder="Site" value={siteId} onChange={setSiteId} w={170} />
          </>
        }
        columns={[
          { key: "inspection_number", label: "Inspection #" },
          { key: "title", label: "Title" },
          { key: "template_name", label: "Template", render: (r) => r.template_name ?? "—" },
          { key: "site_name", label: "Site", render: (r) => r.site_name ?? "—" },
          { key: "scheduled_date", label: "Scheduled", render: (r) => r.scheduled_date ?? "—" },
          { key: "score_pct", label: "Score", render: (r) => (r.score_pct == null ? "—" : `${r.score_pct}%`) },
          { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
        ]}
        emptyLabel="No inspections scheduled yet"
      />

      <Modal opened={modal} onClose={() => setModal(false)} title="Schedule inspection">
        <TextInput
          label="Title"
          required
          value={f.title}
          onChange={(e) => setF({ ...f, title: e.currentTarget.value })}
        />
        <EntitySelect
          endpoint="/api/v1/hse/inspection-templates"
          label="Template"
          mt="xs"
          value={f.template_id}
          onChange={(v) => setF({ ...f, template_id: v })}
        />
        <Group grow mt="xs">
          <SiteSelect label="Site" value={f.site_id} onChange={(v) => setF({ ...f, site_id: v })} />
          <LocationSelect label="Location" value={f.location_id} onChange={(v) => setF({ ...f, location_id: v })} />
        </Group>
        <TextInput
          label="Scheduled date"
          type="date"
          mt="xs"
          value={f.scheduled_date}
          onChange={(e) => setF({ ...f, scheduled_date: e.currentTarget.value })}
        />
        <Button fullWidth mt="md" disabled={!f.title} loading={create.isPending} onClick={() => create.mutate()}>
          Schedule
        </Button>
      </Modal>
    </>
  );
}
