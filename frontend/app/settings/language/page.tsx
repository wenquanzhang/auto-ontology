// SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
// All rights reserved.
// SPDX-License-Identifier: Apache-2.0

import { requireAdmin } from '@/auth/auth-guards';
import { LanguageView } from './LanguageView';

const AdminLanguagePage = async () => {
	await requireAdmin();
	return <LanguageView />;
};

export default AdminLanguagePage;
