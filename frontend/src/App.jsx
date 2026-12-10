
import {
  BrowserRouter,
  Routes,
  Route,
  Link,
} from "react-router-dom";

import MainLayout from "./layouts/MainLayout";

import Dashboard from "./pages/Dashboard";
import Chat from "./pages/Chat";
import Knowledge from "./pages/Knowledge";
import Documents from "./pages/Documents";
import Analytics from "./pages/Analytics";

function NotFound() {
  return (
    <div className="flex min-h-[65vh] items-center justify-center p-6">
      <div className="max-w-md text-center">
        <p className="text-6xl font-bold tracking-tight text-blue-600">
          404
        </p>

        <h1 className="mt-5 text-2xl font-semibold text-slate-900">
          Page not found
        </h1>

        <p className="mt-3 text-sm leading-relaxed text-slate-500">
          The requested page does not exist in the
          KAIRO workspace.
        </p>

        <Link
          to="/"
          className="mt-6 inline-flex rounded-xl bg-blue-600 px-5 py-3 text-sm font-medium text-white hover:bg-blue-700"
        >
          Return to Dashboard
        </Link>
      </div>
    </div>
  );
}

function App() {
  return (
    <BrowserRouter>
      <MainLayout>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/chat" element={<Chat />} />
          <Route path="/knowledge" element={<Knowledge />} />
          <Route path="/documents" element={<Documents />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </MainLayout>
    </BrowserRouter>
  );
}

export default App;
