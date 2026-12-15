import { Component } from 'react'

// Barreira de erro da interface: um erro de render em uma tela não deve
// derrubar o app inteiro (tela branca). Mostra a mensagem e permite recarregar.
export default class ErrorBoundary extends Component {
  state = { error: null }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    // eslint-disable-next-line no-console
    console.error('Relay UI error', error, info)
  }

  render() {
    if (!this.state.error) return this.props.children
    const mensagem = String(this.state.error?.message || this.state.error || 'erro desconhecido')
    return (
      <div className="grid min-h-screen place-items-center bg-bg p-6 text-fg">
        <div className="w-full max-w-lg space-y-3 rounded-lg border border-danger/40 bg-danger-soft p-4">
          <h1 className="text-lg font-bold">Algo deu errado nesta tela</h1>
          <p className="text-sm text-fg">
            A interface encontrou um erro e foi isolada para não derrubar o aplicativo.
          </p>
          <pre className="max-h-40 overflow-auto whitespace-pre-wrap rounded border border-border bg-surface p-2 text-xs text-fg-muted">{mensagem}</pre>
          <button
            type="button"
            className="rounded-md bg-accent px-3 py-1.5 text-sm font-semibold text-bg transition hover:opacity-90"
            onClick={() => window.location.reload()}
          >
            Recarregar
          </button>
        </div>
      </div>
    )
  }
}
