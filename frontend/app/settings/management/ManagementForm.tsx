// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { SettingsSection } from '@/components/settings/SettingsSection';
import { StickyPageHeader } from '@/common/StickyPageHeader';
import { Text, TOOLTIP_CLASS } from '@/common/Text';
import { TextVariant } from '@/enums/text';
import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { Tooltip } from '@nvidia/foundations-react-core';
import { featureFlagsApi } from '@/api/settings';
import { Icon, IconName } from '@/common/icons';
import { Toast } from '@/common/Toast';
import { Toggle } from '@/common/Toggle';
import { ToastVariant } from '@/enums/toast';
import { FEATURE_FLAG_DETAILS, type FeatureFlagKey } from '@/lib/featureFlags';
import { SEMANTIC_LANGUAGE_LABELS, type SemanticOutputLanguage } from '@/lib/semanticLanguage';
import { SemanticLanguageCard } from './SemanticLanguageCard';
import { SemanticCompilationPanel } from './SemanticCompilationPanel';
import { SqlQueryTimeoutCard } from './SqlQueryTimeoutCard';
import { useT } from '@/lib/i18n/provider';

const COMPILATION_HINT =
	'When enabled, the ingestion service compiles the semantic layer for every connected database on startup and once every 24 hours. Enabling it also triggers a compilation run immediately.';

const PAGE_HINT =
	"Turn features on or off for the whole instance. A change is saved immediately and overrides the deployment's environment and defaults.";

const SEMANTIC_COMPILATION_KEY = 'semantic_compilation_enabled' satisfies FeatureFlagKey;

// Shown in the Agent section with the SQL timeout instead of their registry group.
const AGENT_FLAGS: FeatureFlagKey[] = [
	'visualization_enabled',
	'kumo_prediction_enabled',
	'conversation_verify_enabled',
	'conversation_enabled',
	'app_conversation_enabled',
	'conversation_briefing_enabled',
];

// Groups in the order their first flag appears in the registry. Semantic
// Compilation and the agent flags are left out: they get their own sections.
const FLAG_GROUPS = (Object.keys(FEATURE_FLAG_DETAILS) as FeatureFlagKey[])
	.filter((key) => key !== SEMANTIC_COMPILATION_KEY && !AGENT_FLAGS.includes(key))
	.reduce<{ name: string; keys: FeatureFlagKey[] }[]>((groups, key) => {
		const { group } = FEATURE_FLAG_DETAILS[key];
		const existing = groups.find((entry) => entry.name === group);
		if (existing) existing.keys.push(key);
		else groups.push({ name: group, keys: [key] });
		return groups;
	}, []);

// Rendered above the Semantic Compilation section; every other group follows it.
const CATALOG_INGEST_GROUP = 'Catalog Ingest';
const GROUPS_BEFORE_COMPILATION = FLAG_GROUPS.filter(
	(group) => group.name === CATALOG_INGEST_GROUP,
);
const GROUPS_AFTER_COMPILATION = FLAG_GROUPS.filter((group) => group.name !== CATALOG_INGEST_GROUP);

export const ManagementForm = ({
	initialFlags,
	initialTimeoutSeconds,
	initialLanguage,
	hasDatabases,
}: {
	initialFlags: Record<FeatureFlagKey, boolean>;
	initialTimeoutSeconds: number;
	initialLanguage: SemanticOutputLanguage;
	hasDatabases: boolean;
}) => {
	const t = useT();
	// Seeded from the server (see page.tsx) so the correct state renders on first
	// paint; updated optimistically and rolled back if the save fails.
	const router = useRouter();
	const [flags, setFlags] = useState(initialFlags);
	const [saving, setSaving] = useState<Set<FeatureFlagKey>>(() => new Set());
	const [error, setError] = useState<string | null>(null);
	const [message, setMessage] = useState<string | null>(null);
	// Bumped only after an enable save returns, so the status panel refetches
	// once the compilation trigger has been accepted. Watching `enabled` would
	// fetch on the optimistic flip, before that trigger exists.
	const [compilationStatusNonce, setCompilationStatusNonce] = useState(0);

	const showMessage = (text: string) => {
		setError(null);
		setMessage(text);
	};
	const showError = (text: string) => {
		setMessage(null);
		setError(text);
	};

	const setSavingKey = (key: FeatureFlagKey, isSaving: boolean) =>
		setSaving((current) => {
			const next = new Set(current);
			if (isSaving) next.add(key);
			else next.delete(key);
			return next;
		});

	const handleToggle = async (key: FeatureFlagKey) => {
		if (saving.has(key)) return;
		const next = !flags[key];
		const name = t(FEATURE_FLAG_DETAILS[key].name);
		setSavingKey(key, true);
		setError(null);
		setMessage(null);
		setFlags((current) => ({ ...current, [key]: next }));

		const res = await featureFlagsApi.setEnabled(key, next);
		setSavingKey(key, false);

		if (res.error) {
			setFlags((current) => ({ ...current, [key]: !next })); // roll back
			showError(res.message ?? t('Failed to update {name}. Please try again.', { name }));
			return;
		}
		if (key === SEMANTIC_COMPILATION_KEY && res.enabled) {
			setCompilationStatusNonce((nonce) => nonce + 1);
		}
		showMessage(res.enabled ? t('{name} enabled.', { name }) : t('{name} disabled.', { name }));
		// The nav and Discovery filters are server-rendered from these flags.
		router.refresh();
	};

	const renderFlagCard = (key: FeatureFlagKey) => {
		const name = t(FEATURE_FLAG_DETAILS[key].name);
		const description = t(FEATURE_FLAG_DETAILS[key].description);
		return (
			<div
				key={key}
				className="flex items-center justify-between rounded-lg border border-divider bg-surface-default   px-4 py-3"
			>
				<div className="flex flex-col pr-4">
					<span className="text-sm font-semibold text-heading">{name}</span>
					<span className="text-xs text-secondary">{description}</span>
				</div>
				<Toggle
					checked={flags[key]}
					aria-label={name}
					disabled={saving.has(key)}
					onChange={() => handleToggle(key)}
				/>
			</div>
		);
	};

	const renderFlagGroup = (group: { name: string; keys: FeatureFlagKey[] }) => (
		<SettingsSection key={group.name} title={t(group.name)} bodyClassName="flex flex-col gap-3">
			{group.keys.map(renderFlagCard)}
		</SettingsSection>
	);

	return (
		<div className="h-full overflow-auto p-10">
			<StickyPageHeader contentClassName="max-w-[900px]">
				<div className="flex items-center gap-2">
					<Icon name={IconName.Settings} className="h-6 w-6 shrink-0 text-body" />
					<Text as="h1" variant={TextVariant.PageTitle}>
						{t('Configurations')}
					</Text>
					<Tooltip
						slotContent={t(PAGE_HINT)}
						side="bottom"
						align="start"
						className={TOOLTIP_CLASS}
					>
						<button
							type="button"
							aria-label={t(PAGE_HINT)}
							className="flex cursor-pointer items-center text-secondary transition-colors hover:text-heading"
						>
							<Icon name={IconName.Info} className="h-6 w-6" />
						</button>
					</Tooltip>
				</div>
			</StickyPageHeader>
			<div className="mx-auto max-w-[900px]">
				<div className="flex flex-col gap-5">
					{GROUPS_BEFORE_COMPILATION.map(renderFlagGroup)}

					<SettingsSection
						title={t('Semantic Compilation')}
						hint={t(COMPILATION_HINT)}
						bodyClassName="flex flex-col gap-3"
					>
						<SemanticCompilationPanel
							enabled={flags[SEMANTIC_COMPILATION_KEY]}
							statusNonce={compilationStatusNonce}
							hasDatabases={hasDatabases}
							onMessage={showMessage}
							onError={showError}
						>
							<div className="flex items-center justify-between rounded-lg border border-divider bg-surface-default   px-4 py-3">
								<div className="flex flex-col pr-4">
									<span className="text-sm font-semibold text-heading">
										{t('Enable Semantic Compilation')}
									</span>
									<span className="text-xs text-secondary">
										{flags[SEMANTIC_COMPILATION_KEY]
											? t('Running on the 24h schedule.')
											: t('Currently off.')}
									</span>
								</div>
								<Toggle
									checked={flags[SEMANTIC_COMPILATION_KEY]}
									aria-label={t('Enable Semantic Compilation')}
									disabled={saving.has(SEMANTIC_COMPILATION_KEY)}
									onChange={() => handleToggle(SEMANTIC_COMPILATION_KEY)}
								/>
							</div>
						</SemanticCompilationPanel>
						<SemanticLanguageCard
							initialLanguage={initialLanguage}
							onError={showError}
							onSaved={(language) =>
								showMessage(
									t('Semantic generation language set to {language}.', {
										language: SEMANTIC_LANGUAGE_LABELS[language],
									}),
								)
							}
						/>
					</SettingsSection>

					{GROUPS_AFTER_COMPILATION.map(renderFlagGroup)}

					<SettingsSection title={t('Agent')} bodyClassName="flex flex-col gap-3">
						{AGENT_FLAGS.map(renderFlagCard)}
						<SqlQueryTimeoutCard
							initialSeconds={initialTimeoutSeconds}
							onError={showError}
							onSaved={(seconds) =>
								showMessage(
									t('SQL Query Timeout set to {seconds} seconds.', { seconds }),
								)
							}
						/>
					</SettingsSection>
				</div>
			</div>

			<Toast
				open={error !== null}
				message={error ?? ''}
				variant={ToastVariant.Error}
				onClose={() => setError(null)}
			/>
			<Toast
				open={message !== null}
				message={message ?? ''}
				variant={ToastVariant.Success}
				onClose={() => setMessage(null)}
			/>
		</div>
	);
};
