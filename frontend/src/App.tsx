import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { Center, Loader } from "@mantine/core";
import { useAuth } from "./api/auth";
import Shell from "./layout/Shell";
import Login from "./pages/Login";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Permits = lazy(() => import("./pages/permits/Permits"));
const PermitDetail = lazy(() => import("./pages/permits/PermitDetail"));
const PermitNew = lazy(() => import("./pages/permits/PermitNew"));
const Incidents = lazy(() => import("./pages/incidents/Incidents"));
const IncidentDetail = lazy(() => import("./pages/incidents/IncidentDetail"));
const IncidentNew = lazy(() => import("./pages/incidents/IncidentNew"));
const Observations = lazy(() => import("./pages/observations/Observations"));
const ObservationNew = lazy(() => import("./pages/observations/ObservationNew"));
const Inspections = lazy(() => import("./pages/inspections/Inspections"));
const InspectionRun = lazy(() => import("./pages/inspections/InspectionRun"));
const Actions = lazy(() => import("./pages/actions/Actions"));
const MyActions = lazy(() => import("./pages/actions/MyActions"));
const ActionNew = lazy(() => import("./pages/actions/ActionNew"));
const Risks = lazy(() => import("./pages/risk/Risks"));
const RiskDetail = lazy(() => import("./pages/risk/RiskDetail"));
const JSAs = lazy(() => import("./pages/risk/JSAs"));
const Audits = lazy(() => import("./pages/audits/Audits"));
const AuditDetail = lazy(() => import("./pages/audits/AuditDetail"));
const Compliance = lazy(() => import("./pages/compliance/Compliance"));
const Emergency = lazy(() => import("./pages/emergency/Emergency"));
const Environment = lazy(() => import("./pages/environment/Environment"));
const Persons = lazy(() => import("./pages/workforce/Persons"));
const PersonDetail = lazy(() => import("./pages/workforce/PersonDetail"));
const Training = lazy(() => import("./pages/workforce/Training"));
const TrainingMatrix = lazy(() => import("./pages/workforce/TrainingMatrix"));
const PPE = lazy(() => import("./pages/workforce/PPE"));
const Contractors = lazy(() => import("./pages/workforce/Contractors"));
const ContractorDetail = lazy(() => import("./pages/workforce/ContractorDetail"));
const Sites = lazy(() => import("./pages/master/Sites"));
const Activities = lazy(() => import("./pages/master/Activities"));
const Assets = lazy(() => import("./pages/master/Assets"));
const Documents = lazy(() => import("./pages/documents/Documents"));
const NotificationsPage = lazy(() => import("./pages/Notifications"));
const SearchResults = lazy(() => import("./pages/SearchResults"));
const ManagementReviews = lazy(() => import("./pages/management/ManagementReviews"));
const ManagementReviewPack = lazy(() => import("./pages/management/ManagementReviewPack"));
const AdminSettings = lazy(() => import("./pages/admin/AdminSettings"));
const AdminKPIs = lazy(() => import("./pages/admin/AdminKPIs"));
const Employees = lazy(() => import("./pages/workforce/Employees"));

function Protected({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

const Fallback = (
  <Center py="xl">
    <Loader />
  </Center>
);

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        element={
          <Protected>
            <Shell />
          </Protected>
        }
      >
        <Route
          path="/"
          element={
            <Suspense fallback={Fallback}>
              <Dashboard />
            </Suspense>
          }
        />
        {(
          [
            ["/permits", <Permits />],
            ["/permits/new", <PermitNew />],
            ["/permits/:id", <PermitDetail />],
            ["/incidents", <Incidents />],
            ["/incidents/new", <IncidentNew />],
            ["/incidents/:id", <IncidentDetail />],
            ["/observations", <Observations />],
            ["/observations/new", <ObservationNew />],
            ["/inspections", <Inspections />],
            ["/inspections/:id", <InspectionRun />],
            ["/actions", <Actions />],
            ["/actions/my", <MyActions />],
            ["/actions/new", <ActionNew />],
            ["/risks", <Risks />],
            ["/risks/:id", <RiskDetail />],
            ["/jsas", <JSAs />],
            ["/audits", <Audits />],
            ["/audits/:id", <AuditDetail />],
            ["/compliance", <Compliance />],
            ["/emergency", <Emergency />],
            ["/environment", <Environment />],
            ["/persons", <Persons />],
            ["/persons/:id", <PersonDetail />],
            ["/training", <Training />],
            ["/training/matrix", <TrainingMatrix />],
            ["/ppe", <PPE />],
            ["/contractors", <Contractors />],
            ["/contractors/:id", <ContractorDetail />],
            ["/sites", <Sites />],
            ["/activities", <Activities />],
            ["/assets", <Assets />],
            ["/documents", <Documents />],
            ["/notifications", <NotificationsPage />],
            ["/search", <SearchResults />],
            ["/management-reviews", <ManagementReviews />],
            ["/management-reviews/:id", <ManagementReviewPack />],
            ["/admin/settings", <AdminSettings />],
            ["/admin/kpis", <AdminKPIs />],
            ["/employees", <Employees />],
          ] as [string, ReactNode][]
        ).map(([path, el]) => (
          <Route key={path} path={path} element={<Suspense fallback={Fallback}>{el}</Suspense>} />
        ))}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
