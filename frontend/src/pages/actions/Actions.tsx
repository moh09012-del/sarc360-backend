import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Checkbox, Select } from "@mantine/core";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { ActionTransitionButtons, type ActionRow } from "./actionShared";

export default function Actions() {
  const navigate = useNavigate();
  const [status, setStatus] = useState<string | null>(null);
  const [source, setSource] = useState<string | null>(null);
  const [overdue, setOverdue] = useState(false);
  const [refresh, setRefresh] = useState(0);

  return (
    <ListPage<ActionRow>
      title="Actions (CAPA)"
      endpoint="/api/v1/hse/actions"
      extraParams={{
        status: status ?? undefined,
        source_type: source ?? undefined,
        overdue: overdue || undefined,
        _r: refresh,
      }}
      actions={<NewButton label="Action" onClick={() => navigate("/actions/new")} />}
      filters={
        <>
          <Select placeholder="Status" data={["open", "in_progress", "completed", "verified", "closed", "cancelled"]} value={status} onChange={setStatus} clearable w={150} />
          <Select placeholder="Source" data={["incident", "inspection", "audit", "observation", "risk", "compliance", "management_review", "drill", "other"]} value={source} onChange={setSource} clearable w={170} />
          <Checkbox label="Overdue only" checked={overdue} onChange={(e) => setOverdue(e.currentTarget.checked)} />
        </>
      }
      columns={[
        { key: "action_number", label: "Action #" },
        { key: "title", label: "Title" },
        { key: "source_type", label: "Source" },
        { key: "priority", label: "Priority" },
        {
          key: "due_date",
          label: "Due",
          render: (r) => (
            <span style={r.is_overdue ? { color: "#d03b3b", fontWeight: 600 } : undefined}>
              {r.due_date}
              {r.is_overdue ? " ⚠" : ""}
            </span>
          ),
        },
        { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
        {
          key: "_t",
          label: "",
          render: (r) => <ActionTransitionButtons row={r} onDone={() => setRefresh((x) => x + 1)} />,
        },
      ]}
      emptyLabel="No actions"
    />
  );
}
