import { useRef, useState, type ReactNode } from "react"
import type { HealthResponse } from "../api/types"
import '../styles/operator-shell.css'
import {readTheme, saveTheme } from '../theme'
import type { Theme } from '../theme'

interface OperatorShellProps {
    connection: string
    accessMode: HealthResponse['access_mode'] | null
    identityMode: HealthResponse['identity_mode'] | null
    healthError: string
    children: ReactNode
    headerActions?: ReactNode
    investigations: ReactNode
    notices?: ReactNode
}

type Panel = 'inventory' | 'investigations'

const PANEL_LABELS: Record<Panel, string> = {
    inventory: 'Discover',
    investigations: 'Investigate',
}

export default function OperatorShell({
    connection,
    accessMode,
    identityMode,
    healthError,
    headerActions,
    investigations,
    notices,
    children,
}: OperatorShellProps) {

    const [theme, setTheme] = useState<Theme>(readTheme)
    const [preferenceError, setPreferenceError] = useState('')
    const [openPanels, setOpenPanels] = useState<Panel[]>([])
    const [activePanel, setActivePanel] = useState<Panel | null>(null)

    const inventoryButton = useRef<HTMLButtonElement>(null)
    const investigationsButton = useRef<HTMLButtonElement>(null)


    function openPanel(panel: Panel) {
        setOpenPanels((panels) =>
            panels.includes(panel) ? panels : [...panels, panel],
        )
        setActivePanel(panel)
    }

    function closePanel(panel: Panel) {
        const remainingPanels = openPanels.filter((item) => item !== panel)
        setOpenPanels(remainingPanels)
        if (activePanel === panel) {
            setActivePanel(remainingPanels[remainingPanels.length -1] ?? null)
        }

        const railButton =
            panel === 'inventory' ? inventoryButton : inventoryButton
        railButton.current?.focus()
    }

    function toggleTheme() {
        const nextTheme: Theme = theme === 'dark' ? 'light' : 'dark'

        setTheme(nextTheme)

        const saved = saveTheme(nextTheme)

        setPreferenceError(
            saved
                ? ''
                : 'Theme changed for this session. Your browser could not save the preference.',
        )
    }
    return (
        <div className="operator-shell" data-theme={theme}>
            <a className="operator-skip-link" href="#console-main">
                Skip to console
            </a>

            <aside className="operator-rail">
                <span className="operator-monogram" aria-hidden="true">
                    PA
                </span>

                <nav aria-label="Console navigation">
                    <button
                        ref={inventoryButton}
                        type="button"
                        aria-label={PANEL_LABELS.inventory}
                        title={PANEL_LABELS.inventory}
                        aria-pressed={activePanel === 'inventory'}
                        aria-controls="inventory-view"
                        onClick={() => openPanel('inventory')}
                    >
                        <svg
                            viewBox="0 0 24 24"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="1.8"
                            aria-hidden="true"
                            focusable="false"
                        >
                            <rect x="3" y="3" width="7" height="7" rx="1" />
                            <rect x="14" y="3" width="7" height="7" rx="1" />
                            <rect x="3" y="14" width="7" height="7" rx="1" />
                            <rect x="14" y="14" width="7" height="7" rx="1" />
                        </svg>
                    </button>
                    <button
                        ref={investigationsButton}
                        type="button"
                        aria-label="Investigate"
                        title="Investigate"
                        aria-pressed={activePanel === 'investigations'}
                        aria-controls="investigations-view"
                        onClick={() => openPanel('investigations')}
                    >
                        <svg
                            className="operator-investigate-icon"
                            viewBox="0 0 24 24"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth="2"
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            aria-hidden="true"
                            focusable="false"
                        >
                            <path d="M9 3H6a3 3 0 0 0-3 3v3" />
                            <path d="M15 3h3a3 3 0 0 1 3 3v3" />
                            <path d="M21 15v3a3 3 0 0 1-3 3h-3" />
                            <path d="M9 21H6a3 3 0 0 1-3-3v-3" />
                            <path d="M7 12h10" />
                        </svg>
                    </button>
                </nav>
            </aside>
            <main
                id="console-main"
                className="operator-main"
                tabIndex={-1}
            >
                <header className="operator-header">
                    <div className="operator-title-row">
                        <div>
                            <p className="operator-eyebrow">
                                Prohori AI
                            </p>
                            <h1>Security Control Center</h1>
                        </div>
                        <div className="operator-header-actions">
                            <a
                                className="operator-icon-button"
                                href="https://github.com/mdhasan2/prohori-ai"
                                target="_blank"
                                rel="noopener noreferrer"
                                aria-label="Prohori AI on GitHub (opens in a new tab)"
                                title="Prohori AI on GitHub"
                            >
                                <svg
                                    viewBox="0 0 24 24"
                                    fill="none"
                                    stroke="currentColor"
                                    strokeWidth="1.75"
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                    aria-hidden="true"
                                >
                                    <path d="M9 19c-4.3 1.4-4.3-2.5-6-3m12 6v-3.9a3.4 3.4 0 0 0-.9-2.7c3-.3 6.2-1.5 6.2-6.8a5.3 5.3 0 0 0-1.4-3.7 4.9 4.9 0 0 0-.1-3.7S17.7.9 15 2.6a13.4 13.4 0 0 0-7 0C5.3.9 4.2 1.2 4.2 1.2a4.9 4.9 0 0 0-.1 3.7 5.3 5.3 0 0 0-1.4 3.7c0 5.3 3.2 6.5 6.2 6.8a3.4 3.4 0 0 0-.9 2.7V22" />
                                </svg>
                            </a>
                            <button
                                type="button"
                                className="operator-icon-button"
                                onClick={toggleTheme}
                                aria-label={theme == 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
                                title={theme === 'dark' ? 'Switch to light theme' : 'Switch to dark theme'}
                            >
                                <svg
                                    viewBox="0 0 24 24"
                                    fill="none"
                                    stroke="currentColor"
                                    strokeWidth="1.75"
                                    strokeLinecap="round"
                                    strokeLinejoin="round"
                                    aria-hidden="true"
                                >
                                    {theme === 'dark' ? (
                                        <>
                                            <circle cx="12" cy="12" r="4" />
                                            <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19m0-14-1.4 1.4M6.4 17.6 5 19" />
                                        </>
                                    ): (
                                     <path d="M20.9 13.3A9 9 0 0 1 10.7 3.1 9 9 0 1 0 20.9 13.3Z" />
                                    )}
                                </svg>
                            </button>
                            {headerActions}
                        </div>
                    </div>

                    <p role="status" aria-live="polite">
                        Backend: {connection}. API mode: {' '}
                        {accessMode === 'local_only'
                            ? 'Local-only'
                            : 'Unconfirmed'}.
                    </p>

                    <p className="operator-identity">
                        Operator identity:{' '}
                        {identityMode === 'unconfigured'
                            ? 'not configured'
                            : 'unconfirmed'}.
                    </p>

                    {healthError && (
                        <p role="alert">{healthError}</p>
                    )}

                    {preferenceError && (
                        <p
                            role="status"
                            className="operator-preference-note"
                        >
                            {preferenceError}
                        </p>
                    )}
                </header>

                {openPanels.length > 0 && (
                    <div className="operator-tab-strip" role="group" aria-label="Open panels">
                        {openPanels.map((panel) => {
                            const label = PANEL_LABELS[panel]
                            const isActive = activePanel === panel

                            return (
                                <div
                                    key={panel}
                                    className="operator-workspace-tab"
                                    data-active={isActive}
                                >
                                    <button
                                        type="button"
                                        className="operator-tab-select"
                                        aria-pressed={isActive}
                                        aria-controls={`${panel}-view`}
                                        onClick={() => setActivePanel(panel)}
                                    >
                                        {label}
                                    </button>

                                    <button
                                    type="button"
                                    className="operator-tab-close"
                                    aria-label={`Close ${label}`}
                                    title={`Close ${label}`}
                                    onClick={() => closePanel(panel)}
                                >
                                    <span aria-hidden="true">x</span>
                                </button>
                            </div>
                            )
                        })}
                    </div>
                )}

                {notices}

                <div
                    id="inventory-view"
                    className="operator-panel-scrooll"
                    role="region"
                    aria-label={PANEL_LABELS.inventory}
                    hidden={activePanel !== 'inventory'}
                >
                    {children}
                </div>

                <div
                    id="investigations-view"
                    className="operator-panel-scroll"
                    role="region"
                    aria-label="Investigate"
                    hidden={activePanel !== 'investigations'}
                >
                    {investigations}
                </div>
            </main>
        </div>
    )
}