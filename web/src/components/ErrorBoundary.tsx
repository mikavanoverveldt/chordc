import { Component, type ErrorInfo, type ReactNode } from "react";

export class ErrorBoundary extends Component<
  { children: ReactNode },
  { error: Error | null }
> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("chordc editor crashed", error, info);
  }

  reset = () => {
    this.setState({ error: null });
  };

  render() {
    if (this.state.error) {
      const { message, stack } = this.state.error as Error;
      return (
        <div className="fatal-screen" role="alert" data-testid="error-boundary">
          <div className="fatal-body">
            <h1>The editor hit an unexpected error</h1>
            <p>Reload to continue. Your drafts are kept in this browser.</p>
            <p className="muted">If it happens again, copy the details and include them in a bug report.</p>
            <pre>{message}</pre>
            <div className="row">
              <button type="button" className="button primary" onClick={() => window.location.reload()}>
                Reload
              </button>
              <button type="button" className="button" onClick={this.reset}>
                Try again
              </button>
              <button
                type="button"
                className="button"
                onClick={() => void navigator.clipboard?.writeText(stack || message)}
              >
                Copy details
              </button>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
