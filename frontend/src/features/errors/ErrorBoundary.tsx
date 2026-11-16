import { AlertTriangle, RotateCcw } from "lucide-react";
import { Component, type ErrorInfo, type ReactNode } from "react";

import { reportError } from "./reporter";

interface State {
  failed: boolean;
}

/** A screen that crashes shows a friendly message (and is reported) instead of a blank page. */
export class ErrorBoundary extends Component<{ children: ReactNode }, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    reportError(error, { stack: `${error.stack ?? ""}\nComponentes:${info.componentStack ?? ""}` });
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="flex min-h-[60dvh] items-center justify-center p-6">
        <div className="max-w-sm text-center">
          <span className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-[var(--state-today-bg)] text-[var(--state-today-fg)]">
            <AlertTriangle className="h-6 w-6" aria-hidden="true" />
          </span>
          <h1 className="text-lg font-bold text-[var(--text-primary)]">Algo deu errado nesta tela</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            O problema já foi registrado para os administradores. Recarregar costuma resolver.
          </p>
          <button
            type="button"
            onClick={() => location.reload()}
            className="mt-4 inline-flex min-h-11 items-center gap-2 rounded-[var(--radius-sm)] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-white cursor-pointer"
          >
            <RotateCcw className="h-4 w-4" aria-hidden="true" />
            Recarregar
          </button>
        </div>
      </div>
    );
  }
}
