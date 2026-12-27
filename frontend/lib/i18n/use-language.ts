// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

'use client';

import { useCallback, useState } from 'react';
import { useRouter } from 'next/navigation';
import { authClient } from '@/auth/auth-client';
import { useLocale, useSetLocale } from '@/lib/i18n/provider';
import type { Locale } from '@/lib/i18n';

export type LanguageChangeResult = { ok: true } | { ok: false; message: string };

const SAVE_FAILED = 'Failed to save your language preference.';

/**
 * The full language switch: persist to the account first, then apply it — the
 * context updates straight away (no reload), `router.refresh()` re-renders the
 * server parts (page metadata, `<html lang>` when it next streams), and the
 * cookie mirror follows so signed-out pages match. A failed save leaves the
 * current language untouched so the UI never lies about what was stored.
 */
export const useLanguage = () => {
	const locale = useLocale();
	const setLocale = useSetLocale();
	const router = useRouter();
	const [saving, setSaving] = useState(false);

	const changeLanguage = useCallback(
		async (next: Locale): Promise<LanguageChangeResult> => {
			if (next === locale) return { ok: true };
			setSaving(true);
			try {
				const result = await authClient.updateUser({ language: next });
				if (result.error) {
					return { ok: false, message: result.error.message ?? SAVE_FAILED };
				}
				setLocale(next);
				router.refresh();
				return { ok: true };
			} catch {
				return { ok: false, message: SAVE_FAILED };
			} finally {
				setSaving(false);
			}
		},
		[locale, router, setLocale],
	);

	return { locale, saving, changeLanguage };
};
