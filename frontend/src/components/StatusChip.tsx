import { Badge } from "@mantine/core";
import { STATUS_COLORS } from "../theme";

export function StatusChip({ value }: { value: string | null | undefined }) {
  if (!value) return null;
  return (
    <Badge color={STATUS_COLORS[value] ?? "gray"} variant="light" size="sm">
      {value.replace(/_/g, " ")}
    </Badge>
  );
}
