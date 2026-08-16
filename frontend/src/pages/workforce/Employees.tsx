/** HR employee register (legacy /api/v1/employees) — feeds the HSE person registry. */
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button, Modal, NumberInput, Select, Text, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";

interface EmployeeRow {
  id: string;
  employee_number: string;
  full_name_en: string;
  job_title: string;
  department: string | null;
  status: string;
}

const EMPTY = { full_name_en: "", nationality: "", job_title: "", hire_date: "" };

export default function Employees() {
  const qc = useQueryClient();
  const [status, setStatus] = useState<string | null>(null);
  const [modal, setModal] = useState(false);
  const [f, setF] = useState(EMPTY);
  const [salary, setSalary] = useState<number | string>(0);
  const set = (k: keyof typeof EMPTY, v: string) => setF((x) => ({ ...x, [k]: v }));

  const create = useMutation({
    mutationFn: () =>
      api("/api/v1/employees", {
        method: "POST",
        json: {
          full_name_en: f.full_name_en,
          nationality: f.nationality,
          job_title: f.job_title,
          hire_date: f.hire_date,
          basic_salary_sar: Number(salary) || 0,
        },
      }),
    onSuccess: () => {
      notifications.show({ message: "Employee created", color: "teal" });
      setModal(false);
      setF(EMPTY);
      setSalary(0);
      qc.invalidateQueries({ queryKey: ["/api/v1/employees"] });
      qc.invalidateQueries({ queryKey: ["/api/v1/hse/persons"] });
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <>
      <ListPage<EmployeeRow>
        title="Employees"
        endpoint="/api/v1/employees"
        extraParams={{ status: status ?? undefined }}
        actions={<NewButton label="Employee" onClick={() => setModal(true)} />}
        filters={
          <Select
            placeholder="Status"
            data={["active", "on_leave", "terminated"]}
            value={status}
            onChange={setStatus}
            clearable
            w={150}
          />
        }
        columns={[
          { key: "employee_number", label: "Employee #" },
          { key: "full_name_en", label: "Name" },
          { key: "job_title", label: "Job title" },
          { key: "department", label: "Department", render: (r) => r.department ?? "—" },
          { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
        ]}
        emptyLabel="No employees yet"
      />

      <Modal opened={modal} onClose={() => setModal(false)} title="New employee">
        <TextInput
          label="Full name (EN)"
          required
          value={f.full_name_en}
          onChange={(e) => set("full_name_en", e.currentTarget.value)}
        />
        <TextInput
          label="Nationality"
          required
          mt="xs"
          value={f.nationality}
          onChange={(e) => set("nationality", e.currentTarget.value)}
        />
        <TextInput
          label="Job title"
          required
          mt="xs"
          value={f.job_title}
          onChange={(e) => set("job_title", e.currentTarget.value)}
        />
        <TextInput
          label="Hire date"
          type="date"
          required
          mt="xs"
          value={f.hire_date}
          onChange={(e) => set("hire_date", e.currentTarget.value)}
        />
        <NumberInput label="Basic salary (SAR)" mt="xs" min={0} value={salary} onChange={setSalary} />
        <Text size="xs" c="dimmed" mt="sm">
          Creating an employee automatically creates their HSE person profile.
        </Text>
        <Button
          fullWidth
          mt="md"
          disabled={!f.full_name_en || !f.nationality || !f.job_title || !f.hire_date}
          loading={create.isPending}
          onClick={() => create.mutate()}
        >
          Create
        </Button>
      </Modal>
    </>
  );
}
