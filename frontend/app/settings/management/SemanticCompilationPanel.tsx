// SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { Button } from '@/common/Button';
import { ButtonTheme } from '@/enums/button';
import { type ReactNode, useEffect, useState } from 'react';
import { semanticCompilationApi } from '@/api/settings';
import { formatDate } from '@/common/date';
import { Icon, IconName } from '@/common/icons';
import { ConfirmModal } from '@/common/modal';
import { Spinner } from '@/common/Spinner';
import { Hint } from '@/common/Hint';
import { useT } from '@/lib/i18n/provider';

/**
 * What goes with the `semantic_compilation_enabled` toggle: whether a run is
 * going, when the last one finished or failed, and the Reset action. The toggle
 * itself is an ordinary flag owned by the Configuration form, passed in as
 * `children` and rendered between the status and Reset.
 */
export const SemanticCompilationPanel = ({
	enabled,
	statusNonce,
	hasDatabases,
	onMessage,
	onError,
	children,
}: {
	enabled: boolean;
	/** Incremented after an enable save completes, which is when status is current. */
	statusNonce: number;
	hasDatabases: boolean;
	onMessage: (message: string) => void;
	onError: (message: string) => void;
	children: ReactNode;
}) => {
	const t = useT();
	const [confirmModalOpen, setConfirmModalOpen] = useState(false);
	const [running, setRunning] = useState(false);
	const [lastSuccessAt, setLastSuccessAt] = useState<string | null>(null);
	const [lastFailureAt, setLastFailureAt] = useState<string | null>(null);

	// Fetched on mount, then again after an enable save returns. The form bumps
	// `statusNonce` only then: the toggle itself flips earlier, and a fetch at
	// that moment would run before the compilation trigger exists.
	useEffect(() => {
		let current = true;
		semanticCompilationApi
			.getStatus()
			.then((result) => {
				if (!current) return;
				setRunning(result.running);
				setLastSuccessAt(result.last_success_at);
				setLastFailureAt(result.last_failure_at);
			})
			.catch(() => {});
		return () => {
			current = false;
		};
	}, [statusNonce]);

	// Only set when it's more recent than the last success (see history.py),
	// so a stale failure never outlives the run that fixed it.
	const failed = !running && lastFailureAt !== null;
	// A newly enabled instance that hasn't finished its first pass has no
	// history; showing "ready" with a "—" placeholder would be misleading.
	const hasHistory = running || lastSuccessAt !== null || lastFailureAt !== null;

	const handleReset = () => {
		setConfirmModalOpen(false);
		// The ingestion service deletes in the background and answers 202, so the
		// request only starts the reset. Nothing here depends on the response, so
		// it is left unawaited and only a failure to reach the API is surfaced.
		onMessage(t('Semantic layer reset started — it runs in the background.'));
		semanticCompilationApi.reset().catch(() => {
			onError(t('Failed to reset the semantic layer. Please try again.'));
		});
	};

	if (!hasDatabases) {
		return (
			<div className="flex items-center rounded-lg border border-divider bg-surface-default   px-4 py-3">
				<span className="text-sm text-secondary">
					{t('Please connect any data source')}
				</span>
			</div>
		);
	}

	return (
		<div className="flex flex-col gap-3">
			{enabled && hasHistory && (
				<div className="flex items-center justify-between rounded-lg border border-divider bg-surface-default   px-4 py-3">
					<div className="flex flex-col">
						<span className="text-sm font-semibold text-heading">
							{running && t('Semantic compilation is running')}
							{!running && failed && t('Semantic compilation failed')}
							{!running && !failed && t('Semantic compilation is ready')}
						</span>
						<span className="text-xs text-secondary">
							{failed && !running
								? `Last attempt: ${formatDate(lastFailureAt as string, t('MMM DD YYYY, HH:mm Z'))}`
								: `Last semantic compilation: ${
										lastSuccessAt
											? formatDate(lastSuccessAt, t('MMM DD YYYY, HH:mm Z'))
											: '—'
									}`}
						</span>
					</div>
					{running ? (
						<Hint text={t('Semantic Compilation Is Running')}>
							<span>
								<Spinner className="h-6 w-6 shrink-0 text-action-text" />
							</span>
						</Hint>
					) : failed ? (
						<span
							className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-error-bg text-error-text"
							title={t('Semantic Compilation Failed')}
						>
							<Icon name={IconName.Close} className="h-6 w-6" />
						</span>
					) : (
						<span
							className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-action/15 text-action-text"
							title={t('Semantic Compilation Is Ready')}
						>
							<Icon name={IconName.Check} className="h-6 w-6" />
						</span>
					)}
				</div>
			)}

			{children}

			{enabled && (
				<div className="flex items-center justify-between rounded-lg border border-divider bg-surface-default   px-4 py-3">
					<div className="flex flex-col pr-4">
						<span className="text-sm font-semibold text-heading">
							{t('Reset Semantic Layer')}
						</span>
						<span className="text-xs text-secondary">
							{t(
								'Deletes the semantic layer for every database, and rebuild it from scratch.',
							)}
						</span>
					</div>
					<Button
						theme={ButtonTheme.DangerOutline}
						iconPosition="left"
						onClick={() => setConfirmModalOpen(true)}
					>
						<Icon name={IconName.Refresh} className="h-6 w-6" aria-hidden />
						{t('Reset')}
					</Button>
				</div>
			)}

			<ConfirmModal
				open={confirmModalOpen}
				title={t('Reset Semantic Layer')}
				icon={IconName.Refresh}
				message={t('This deletes the semantic layer and a rebuild will be triggered.')}
				confirmLabel={t('Reset')}
				onConfirm={handleReset}
				onCancel={() => setConfirmModalOpen(false)}
			/>
		</div>
	);
};
