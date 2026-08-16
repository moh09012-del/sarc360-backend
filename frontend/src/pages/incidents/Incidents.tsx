import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Select } from "@mantine/core";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { IncidentCategorySelect, SiteSelect } from "../../components/selects";

interface Row {
  id: string;
  incident_number: string;
  title: string;
  severity: number;
  status: string;
  occurred_at: string;
}

export default function Incidents() {
  const navigate = useNavigate();
  const [status, setStatus] = useState<string | null>(null);
  const [categoryId, setCategoryId] = useState<string | null>(null);
  const [siteId, setSiteId] = useState<string | null>(null);

  return (
    <ListPage<Row>
      title="Incidents"
      endpoint="/api/v1/hse/incidents"
      extraParams={{
        status: status ?? undefined,
        category_id: categoryId ?? undefined,
        site_id: siteId ?? undefined,
      }}
      actions={<NewButton label="Incident" onClick={() => navigate("/incidents/new")} />}
      onRowClick={(r) => navigate(`/incidents/${r.id}`)}
      filters={
        <>
          <Select
            placeholder="Status"
            data={["reported", "under_investigation", "pending_approval", "closed"]}
            value={status}
            onChange={setStatus}
            clearable
            w={170}
          />
          <IncidentCategorySelect placeholder="Category" value={categoryId} onChange={setCategoryId} w={170} />
          <SiteSelect placeholder="Site" value={siteId} onChange={setSiteId} w={160} />
        </>
      }
      columns={[
        { key: "incident_number", label: "Incident #" },
        { key: "title", label: "Title" },
        { key: "severity", label: "Severity" },
        { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
        {
          key: "occurred_at",
          label: "Occurred",
          render: (r) => new Date(r.occurred_at).toLocaleString(),
        },
      ]}
      emptyLabel="No incidents recorded"
    />
  );
}
