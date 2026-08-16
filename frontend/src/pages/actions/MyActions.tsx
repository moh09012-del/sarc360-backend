/** My Actions queue — the field user's daily to-do (council flagship screen). */
import { useState } from "react";
import { ListPage } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { ActionTransitionButtons, type ActionRow } from "./actionShared";

export default function MyActions() {
  const [refresh, setRefresh] = useState(0);
  return (
    <ListPage<ActionRow>
      title="My Actions"
      endpoint="/api/v1/hse/actions/my"
      extraParams={{ _r: refresh }}
      searchable={false}
      columns={[
        { key: "action_number", label: "#" },
        { key: "title", label: "Title" },
        {
          key: "due_date",
          label: "Due",
          render: (r) => (
            <span style={r.is_overdue ? { color: "#d03b3b", fontWeight: 600 } : undefined}>
              {r.due_date}
              {r.is_overdue ? " ⚠ overdue" : ""}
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
      emptyLabel="Nothing assigned to you — nice."
    />
  );
}
