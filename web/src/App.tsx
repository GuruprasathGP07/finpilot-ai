import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AskScreen } from "./screens/AskScreen";
import { BalancesScreen } from "./screens/BalancesScreen";
import { BillsScreen } from "./screens/BillsScreen";
import { IssuesScreen } from "./screens/IssuesScreen";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<Navigate to="/bills" replace />} />
          <Route path="/bills" element={<BillsScreen />} />
          <Route path="/balances" element={<BalancesScreen />} />
          <Route path="/issues" element={<IssuesScreen />} />
          <Route path="/ask" element={<AskScreen />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
