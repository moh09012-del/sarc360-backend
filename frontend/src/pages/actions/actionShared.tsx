import { useState } from "react";
import { Button, Group, Modal, Textarea } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";

export interface ActionRow {
  id: string;
  action_number: string;
  title: string;
  source_type: string;
  priority: string;
  due_date: string;
  status: string;
  is_overdue?: boolean;
}

/** Inline lifecycle buttons: start → complete → verify → close. */
export function ActionTransitionButtons({ row, onDone }: { row: ActionRow; onDone: () => void }) {
  const [modal, setModal] = useState<string | null>(null);
  const [notes, setNotes] = useState("");

  const run = async (action: string, body: Record<string, unknown> = {}) => {
    try {
      await api(`/api/v1/hse/actions/${row.id}/transitions/${action}`, { method: "POST", json: body });
      setModal(null);
      setNotes("");
      onDone();
    } catch (e) {
      notifications.show({ message: (e as Error).message, color: "red", autoClose: 7000 });
    }
  };

  return (
    <Group gap={4} wrap="nowrap" onClick={(e) => e.stopPropagation()}>
      {row.status === "open" && (
        <Button size="compact-xs" variant="light" onClick={() => run("start")}>
          Start
        </Button>
      )}
      {row.status === "in_progress" && (
        <Button size="compact-xs" variant="light" onClick={() => setModal("complete")}>
          Complete
        </Button>
      )}
      {row.status === "completed" && (
        <Button size="compact-xs" variant="light" color="cyan" onClick={() => setModal("verify")}>
          Verify
        </Button>
      )}
      {row.status === "verified" && (
        <Button size="compact-xs" variant="light" color="green" onClick={() => run("close")}>
          Close
        </Button>
      )}
      <Modal
        opened={!!modal}
        onClose={() => setModal(null)}
        title={modal === "complete" ? "Complete action" : "Verify action"}
      >
        <Textarea
          label={modal === "complete" ? "Completion notes (required)" : "Verification notes"}
          value={notes}
          onChange={(e) => setNotes(e.currentTarget.value)}
          minRows={3}
        />
        <Button
          fullWidth
          mt="md"
          disabled={modal === "complete" && !notes}
          onClick={() =>
            run(modal!, modal === "complete" ? { completion_notes: notes } : { verification_notes: notes })
          }
        >
          Confirm
        </Button>
      </Modal>
    </Group>
  );
}
