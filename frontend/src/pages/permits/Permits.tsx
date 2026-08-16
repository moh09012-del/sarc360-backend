import { useNavigate } from "react-router-dom";
import { Select } from "@mantine/core";
import { useState } from "react";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { PermitTypeSelect, SiteSelect } from "../../components/selects";

interface PermitRow {
  id: string;
  permit_number: string;
  title: string;
  status: string;
  valid_from: string | null;
  valid_to: string | null;
}

const STATUSES = ["draft", "submitted", "approved", "issued", "active", "suspended", "closed", "cancelled", "rejected"];

export default function Permits() {
  const navigate = useNavigate();
  const [status, setStatus] = useState<string | null>(null);
  const [typeId, setTypeId] = useState<string | null>(null);
  const [siteId, setSiteId] = useState<string | null>(null);

  return (
    <ListPage<PermitRow>
      title="Permits to Work"
      endpoint="/api/v1/hse/permits"
      extraParams={{ status: status ?? undefined, permit_type_id: typeId ?? undefined, site_id: siteId ?? undefined }}
      actions={<NewButton label="Permit" onClick={() => navigate("/permits/new")} />}
      onRowClick={(r) => navigate(`/permits/${r.id}`)}
      filters={
        <>
          <Select placeholder="Status" data={STATUSES} value={status} onChange={setStatus} clearable w={140} />
          <PermitTypeSelect placeholder="Type" value={typeId} onChange={setTypeId} w={170} />
          <SiteSelect placeholder="Site" value={siteId} onChange={setSiteId} w={170} />
        </>
      }
      columns={[
        { key: "permit_number", label: "Permit #" },
        { key: "title", label: "Title" },
        { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
        {
          key: "valid_to",
          label: "Valid until",
          render: (r) => (r.valid_to ? new Date(r.valid_to).toLocaleString() : "—"),
        },
      ]}
      emptyLabel="No permits — create the first one"
    />
  );
}
