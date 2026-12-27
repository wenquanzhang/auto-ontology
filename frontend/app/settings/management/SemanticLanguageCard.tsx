// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useState } from 'react';
import { semanticOutputLanguageApi } from '@/api/settings';
import { Button } from '@/common/Button';
import { ButtonTheme, Size } from '@/enums/button';
import { Icon, IconName } from '@/common/icons';
import { Select } from '@/common/Input';
import {
	SEMANTIC_LANGUAGE_LABELS,
	SEMANTIC_OUTPUT_LANGUAGES,
	isSemanticOutputLanguage,
	readSemanticOutputLanguage,
	type SemanticOutputLanguage,
} from '@/lib/semanticLanguage';
import { useT } from '@/lib/i18n/provider';

/**
 * The language semantic layers are generated in. Stored as `en` or `zh-CN`,
 * not as the UI locale: it only chooses what the next compilation writes.
 */
export const SemanticLanguageCard = ({
	initialLanguage,
	onError,
	onSaved,
}: {
	initialLanguage: SemanticOutputLanguage;
	onError: (message: string) => void;
	/** Called after the server accepted the new value, with the value it holds. */
	onSaved: (language: SemanticOutputLanguage) => void;
}) => {
	const t = useT();
	// `language` is what the server holds; `draft` is the picker's value.
	const [language, setLanguage] = useState(initialLanguage);
	const [draft, setDraft] = useState<SemanticOutputLanguage>(initialLanguage);
	const [saving, setSaving] = useState(false);

	const dirty = draft !== language;

	const handleSave = async () => {
		if (saving || !dirty) return;
		setSaving(true);

		const res = await semanticOutputLanguageApi.set(draft);
		if (res.error) {
			setSaving(false);
			onError(res.message ?? t('Failed to update setting. Please try again.'));
			return;
		}

		// Read the value back after saving so the picker reflects what the
		// server actually stores, not just what this request sent.
		const reload = await semanticOutputLanguageApi.get();
		setSaving(false);

		const confirmed = reload.error ? res.language : readSemanticOutputLanguage(reload.language);
		setLanguage(confirmed);
		setDraft(confirmed);
		onSaved(confirmed);
	};

	return (
		<form
			className="flex items-center justify-between gap-3 rounded-lg border border-divider bg-surface-default   px-4 py-3"
			onSubmit={(e) => {
				e.preventDefault();
				void handleSave();
			}}
		>
			<div className="flex min-w-0 flex-col">
				<label
					htmlFor="semantic-generation-language"
					className="text-sm font-semibold text-heading"
				>
					{t('Semantic generation language')}
				</label>
				<span className="text-xs text-secondary">
					{t(
						'Only affects semantic layers generated or recompiled from now on; existing or imported content is not translated automatically.',
					)}
				</span>
			</div>
			<div className="flex shrink-0 items-center gap-3">
				<Select
					id="semantic-generation-language"
					value={draft}
					disabled={saving}
					className="w-36"
					onChange={(e) => {
						if (isSemanticOutputLanguage(e.target.value)) setDraft(e.target.value);
					}}
				>
					{SEMANTIC_OUTPUT_LANGUAGES.map((value) => (
						<option key={value} value={value}>
							{SEMANTIC_LANGUAGE_LABELS[value]}
						</option>
					))}
				</Select>
				<Button
					theme={ButtonTheme.Primary}
					size={Size.REGULAR}
					type="submit"
					disabled={saving || !dirty}
					iconPosition={saving ? undefined : 'left'}
				>
					{saving ? null : <Icon name={IconName.Save} className="h-6 w-6" aria-hidden />}
					{saving ? t('Saving…') : t('Save')}
				</Button>
			</div>
		</form>
	);
};
