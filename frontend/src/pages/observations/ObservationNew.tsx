/** Single-screen mobile observation report — ≤6 inputs (council flagship). */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { Button, Paper, SegmentedControl, Stack, Textarea, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { LocationSelect, SiteSelect } from "../../components/selects";

export default function ObservationNew() {
  const navigate = useNavigate();
  const [type, setType] = useState("unsafe_condition");
  const [description, setDescription] = useState("");
  const [siteId, setSiteId] = useState<string | null>(null);
  const [locationId, setLocationId] = useState<string | null>(null);
  const [immediateAction, setImmediateAction] = useState("");

  const create = useMutation({
    mutationFn: () =>
      api("/api/v1/hse/observations", {
        method: "POST",
        json: {
          observation_type: type,
          description,
          site_id: siteId || undefined,
          location_id: locationId || undefined,
          immediate_action: immediateAction || undefined,
          observed_at: new Date().toISOString(),
        },
      }),
    onSuccess: () => {
      notifications.show({ message: "Observation submitted — thank you", color: "teal" });
      navigate("/observations");
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <Stack maw={480}>
      <Title order={3}>Report Observation</Title>
      <Paper p="md">
        <Stack gap="sm">
          <SegmentedControl
            fullWidth
            value={type}
            onChange={setType}
            data={[
              { value: "positive", label: "👍 Positive" },
              { value: "unsafe_act", label: "Unsafe act" },
              { value: "unsafe_condition", label: "Unsafe condition" },
              { value: "improvement", label: "Improvement" },
            ]}
          />
          <Textarea
            label="What did you observe?"
            required
            minRows={4}
            value={description}
            onChange={(e) => setDescription(e.currentTarget.value)}
          />
          <SiteSelect label="Site" value={siteId} onChange={setSiteId} />
          <LocationSelect label="Location" value={locationId} onChange={setLocationId} />
          <Textarea
            label="Immediate action taken (if any)"
            minRows={2}
            value={immediateAction}
            onChange={(e) => setImmediateAction(e.currentTarget.value)}
          />
          <Button size="lg" fullWidth disabled={!description} loading={create.isPending} onClick={() => create.mutate()}>
            Submit
          </Button>
        </Stack>
      </Paper>
    </Stack>
  );
}
