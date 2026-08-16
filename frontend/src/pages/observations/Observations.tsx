import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Select } from "@mantine/core";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { SiteSelect } from "../../components/selects";

interface Row {
  id: string;
  observation_number: string;
  observation_type: string;
  description: string;
  status: string;
  observed_at: string;
}

export default function Observations() {
  const navigate = useNavigate();
  const [type, setType] = useState<string | null>(null);
  const [siteId, setSiteId] = useState<string | null>(null);

  return (
    <ListPage<Row>
      title="Safety Observations"
      endpoint="/api/v1/hse/observations"
      extraParams={{ observation_type: type ?? undefined, site_id: siteId ?? undefined }}
      actions={<NewButton label="Observation" onClick={() => navigate("/observations/new")} />}
      filters={
        <>
          <Select placeholder="Type" data={["positive", "unsafe_act", "unsafe_condition", "improvement"]} value={type} onChange={setType} clearable w={180} />
          <SiteSelect placeholder="Site" value={siteId} onChange={setSiteId} w={170} />
        </>
      }
      columns={[
        { key: "observation_number", label: "#" },
        { key: "observation_type", label: "Type", render: (r) => <StatusChip value={r.observation_type} /> },
        { key: "description", label: "Description", render: (r) => r.description.slice(0, 90) },
        { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
        { key: "observed_at", label: "When", render: (r) => new Date(r.observed_at).toLocaleDateString() },
      ]}
      emptyLabel="No observations yet — report the first one"
    />
  );
}
