/** Training — course catalogue + completion records. */
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Badge, Button, Checkbox, Modal, NumberInput, Tabs, TextInput,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { useOptions } from "../../components/selects";

interface CourseRow {
  id: string;
  code: string;
  title: string;
  category: string | null;
  validity_months: number | null;
  is_mandatory: boolean;
}

interface RecordRow {
  id: string;
  person_id: string;
  course_id: string;
  completed_date: string;
  expiry_date: string | null;
  result: string;
}

function CoursesTab() {
  const qc = useQueryClient();
  const [modal, setModal] = useState(false);
  const [code, setCode] = useState("");
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("");
  const [validity, setValidity] = useState<number | string>("");
  const [mandatory, setMandatory] = useState(false);

  const create = useMutation({
    mutationFn: () =>
      api("/api/v1/hse/training-courses", {
        method: "POST",
        json: {
          code,
          title,
          category: category || undefined,
          validity_months: validity === "" ? undefined : Number(validity),
          is_mandatory: mandatory,
        },
      }),
    onSuccess: () => {
      notifications.show({ message: "Course created", color: "teal" });
      setModal(false);
      setCode(""); setTitle(""); setCategory(""); setValidity(""); setMandatory(false);
      qc.invalidateQueries({ queryKey: ["/api/v1/hse/training-courses"] });
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <>
      <ListPage<CourseRow>
        title="Courses"
        endpoint="/api/v1/hse/training-courses"
        actions={<NewButton label="Course" onClick={() => setModal(true)} />}
        columns={[
          { key: "code", label: "Code" },
          { key: "title", label: "Title" },
          { key: "category", label: "Category", render: (r) => r.category ?? "—" },
          {
            key: "validity_months",
            label: "Validity (months)",
            render: (r) => r.validity_months ?? "—",
          },
          { key: "is_mandatory", label: "Mandatory", render: (r) => (r.is_mandatory ? "✓" : "") },
        ]}
        emptyLabel="No courses yet"
      />
      <Modal opened={modal} onClose={() => setModal(false)} title="New training course">
        <TextInput label="Code" required value={code} onChange={(e) => setCode(e.currentTarget.value)} />
        <TextInput label="Title" required mt="xs" value={title} onChange={(e) => setTitle(e.currentTarget.value)} />
        <TextInput label="Category" mt="xs" value={category} onChange={(e) => setCategory(e.currentTarget.value)} />
        <NumberInput label="Validity (months)" mt="xs" min={1} value={validity} onChange={setValidity} />
        <Checkbox
          label="Mandatory for all persons"
          mt="sm"
          checked={mandatory}
          onChange={(e) => setMandatory(e.currentTarget.checked)}
        />
        <Button
          fullWidth
          mt="md"
          disabled={!code || !title}
          loading={create.isPending}
          onClick={() => create.mutate()}
        >
          Create
        </Button>
      </Modal>
    </>
  );
}

function RecordsTab() {
  const [expiring, setExpiring] = useState<number | string>("");
  const [expired, setExpired] = useState(false);
  const { data: personOpts } = useOptions("/api/v1/hse/persons", "full_name");
  const { data: courseOpts } = useOptions("/api/v1/hse/training-courses", "title");
  const personName = (id: string) => personOpts?.find((o) => o.value === id)?.label ?? id;
  const courseName = (id: string) => courseOpts?.find((o) => o.value === id)?.label ?? id;

  return (
    <ListPage<RecordRow>
      title="Records"
      endpoint="/api/v1/hse/training-records"
      searchable={false}
      extraParams={{
        expiring_within_days: expiring === "" ? undefined : Number(expiring),
        expired: expired || undefined,
      }}
      filters={
        <>
          <NumberInput
            placeholder="Expiring within (days)"
            min={1}
            value={expiring}
            onChange={setExpiring}
            w={200}
          />
          <Checkbox
            label="Expired only"
            checked={expired}
            onChange={(e) => setExpired(e.currentTarget.checked)}
          />
        </>
      }
      columns={[
        { key: "person_id", label: "Person", render: (r) => personName(r.person_id) },
        { key: "course_id", label: "Course", render: (r) => courseName(r.course_id) },
        { key: "completed_date", label: "Completed" },
        { key: "expiry_date", label: "Expiry", render: (r) => r.expiry_date ?? "—" },
        {
          key: "result",
          label: "Result",
          render: (r) => (
            <Badge
              size="sm"
              variant="light"
              color={r.result === "passed" ? "teal" : r.result === "failed" ? "red" : "blue"}
            >
              {r.result}
            </Badge>
          ),
        },
      ]}
      emptyLabel="No training records"
    />
  );
}

export default function Training() {
  return (
    <Tabs defaultValue="courses" keepMounted={false}>
      <Tabs.List mb="md">
        <Tabs.Tab value="courses">Courses</Tabs.Tab>
        <Tabs.Tab value="records">Records</Tabs.Tab>
      </Tabs.List>
      <Tabs.Panel value="courses">
        <CoursesTab />
      </Tabs.Panel>
      <Tabs.Panel value="records">
        <RecordsTab />
      </Tabs.Panel>
    </Tabs>
  );
}
