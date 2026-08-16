import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button, Checkbox, Modal, NumberInput, Stack } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage } from "../../components/ListPage";

interface Row {
  id: string; code: string; name: string; formula_key: string; unit: string | null;
  category: string; target_value: string | null; is_enabled: boolean; display_order: number;
}

export default function AdminKPIs() {
  const qc = useQueryClient();
  const [edit, setEdit] = useState<Row | null>(null);
  const [f, setF] = useState<{ target_value: number | string | null; is_enabled: boolean; display_order: number | string }>({ target_value: null, is_enabled: true, display_order: 100 });

  const save = useMutation({
    mutationFn: () =>
      api(`/api/v1/hse/kpi-definitions/${edit!.id}`, {
        method: "PATCH",
        json: {
          target_value: f.target_value === "" ? null : f.target_value,
          is_enabled: f.is_enabled,
          display_order: f.display_order,
        },
      }),
    onSuccess: () => {
      setEdit(null);
      qc.invalidateQueries({ queryKey: ["/api/v1/hse/kpi-definitions"] });
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <>
      <ListPage<Row>
        title="KPI Definitions"
        endpoint="/api/v1/hse/kpi-definitions"
        searchable={false}
        columns={[
          { key: "code", label: "Code" },
          { key: "name", label: "Name" },
          { key: "formula_key", label: "Calculator" },
          { key: "unit", label: "Unit" },
          { key: "category", label: "Category" },
          { key: "target_value", label: "Target", render: (r) => r.target_value ?? "—" },
          { key: "is_enabled", label: "Enabled", render: (r) => (r.is_enabled ? "✓" : "—") },
          {
            key: "_e", label: "",
            render: (r) => (
              <Button size="compact-xs" variant="light" onClick={(e) => {
                e.stopPropagation();
                setEdit(r);
                setF({ target_value: r.target_value ? Number(r.target_value) : null, is_enabled: r.is_enabled, display_order: r.display_order });
              }}>
                Edit
              </Button>
            ),
          },
        ]}
      />
      <Modal opened={!!edit} onClose={() => setEdit(null)} title={`Edit ${edit?.code}`}>
        <Stack gap="sm">
          <NumberInput label="Target value" value={f.target_value as number} onChange={(v) => setF({ ...f, target_value: v })} decimalScale={3} />
          <NumberInput label="Display order" value={f.display_order as number} onChange={(v) => setF({ ...f, display_order: v })} />
          <Checkbox label="Enabled" checked={f.is_enabled} onChange={(e) => setF({ ...f, is_enabled: e.currentTarget.checked })} />
          <Button onClick={() => save.mutate()} loading={save.isPending}>Save</Button>
        </Stack>
      </Modal>
    </>
  );
}
