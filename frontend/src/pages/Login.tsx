import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Alert, Button, Center, Paper, PasswordInput, Stack, Text, TextInput, Title,
} from "@mantine/core";
import { useAuth } from "../api/auth";

const DEFAULT_TENANT = import.meta.env.VITE_DEFAULT_TENANT_ID ?? "00000001-0000-0000-0000-000000000001";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(DEFAULT_TENANT, email, password);
      navigate("/");
    } catch (err) {
      setError((err as Error).message || "Login failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Center h="100vh" bg="gray.0">
      <Paper p="xl" w={380} shadow="md">
        <form onSubmit={submit}>
          <Stack>
            <div>
              <Title order={2} c="brand.7">
                PHEHSE 360
              </Title>
              <Text c="dimmed" size="sm">
                Health, Safety, Environment & Compliance Management
              </Text>
            </div>
            {error && (
              <Alert color="red" variant="light">
                {error}
              </Alert>
            )}
            <TextInput
              label="Email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.currentTarget.value)}
              autoComplete="username"
            />
            <PasswordInput
              label="Password"
              required
              value={password}
              onChange={(e) => setPassword(e.currentTarget.value)}
              autoComplete="current-password"
            />
            <Button type="submit" loading={busy} fullWidth>
              Sign in
            </Button>
          </Stack>
        </form>
      </Paper>
    </Center>
  );
}
