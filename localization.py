"""French and Arabic UI translations for the desktop application."""
from __future__ import annotations

import re

from typing import Any

try:                                                      # PyQt6 est facultatif hors interface bureau
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QAbstractButton, QComboBox, QLabel, QLineEdit, QTableWidget, QWidget
except Exception:                                         # noqa: BLE001
    Qt = None                                             # type: ignore[assignment]
    QAbstractButton = QComboBox = QLabel = QLineEdit = QTableWidget = QWidget = Any  # type: ignore[misc,assignment]

try:                                                      # interface classique archivée : dépendance facultative
    from qfluentwidgets import ComboBox as FluentComboBox
except Exception:                                         # noqa: BLE001
    FluentComboBox = None


AR = {
    "Gestion de Troupeau Laitier": "إدارة قطيع الأبقار الحلوب",
    "Animals farm": 'إدارة قطيع الأبقار الحلوب',
    "Tableau de bord": "لوحة المعلومات",
    "Vaches & reproduction": "الأبقار والتكاثر",
    "Génisses": "العجلات",
    "Veaux": "العجول",
    "Production laitière": "إنتاج الحليب",
    "Rationnement": "التغذية",
    "Santé": "الصحة",
    "Reproduction avancée": "التكاثر المتقدم",
    "Tâches": "المهام",
    "Coûts de production": "تكاليف الإنتاج",
    "Rapports": "التقارير",
    "Rapports et comparaison": "التقارير والمقارنة",
    "Coûts et rentabilité": "التكاليف والربحية",
    "Croissance": "النمو",
    "Historique": "سجل التغييرات",
    "À propos": "حول التطبيق",
    "Paramètres": "الإعدادات",
    "Importer depuis Excel": "استيراد من Excel",
    "Sauvegarder la base": "نسخ قاعدة البيانات احتياطياً",
    "Annuler la dernière modification": "التراجع عن آخر تعديل",
    "Notifications": "الإشعارات",
    "Voir la liste ›": "عرض القائمة ›",
    "Aucun animal concerné": "لا توجد حيوانات معنية",
    "Tableau de bord": "لوحة المعلومات",
    "Indicateurs de reproduction": "مؤشرات التكاثر",
    "Graphiques": "الرسوم البيانية",
    "Alertes": "التنبيهات",
    "Sélectionner": "اختيار",
    "Enregistrer": "حفظ",
    "Annuler": "إلغاء",
    "Fermer": "إغلاق",
    "Ajouter": "إضافة",
    "Supprimer": "حذف",
    "Modifier": "تعديل",
    "Date": "التاريخ",
    "Animal": "الحيوان",
    "Troupeau": "القطيع",
    "Vache": "بقرة",
    "Génisse": "عجلة",
    "Veau": "عجل",
    "Femelle": "أنثى",
    "Mâle": "ذكر",
    "Détails": "التفاصيل",
    "Observations": "ملاحظات",
    "Type": "النوع",
    "Statut": "الحالة",
    "Poids (kg)": "الوزن (كغ)",
    "Échéance": "تاريخ الاستحقاق",
    "Coûts": "التكاليف",
    "Recettes": "الإيرادات",
    "Marge": "الهامش",
    "À faire": "قيد الانتظار",
    "Fait": "منجز",
    "Terminer la tâche sélectionnée": "إنهاء المهمة المحددة",
    "Ajouter une tâche": "إضافة مهمة",
    "Résumé de la semaine": "ملخص الأسبوع",
    "À faire aujourd'hui": "مهام اليوم",
    "Tâches du jour et échéances proches": "مهام اليوم والاستحقاقات القادمة",
    "Résumé hebdomadaire": "الملخص الأسبوعي",
    "Tâches à venir": "المهام القادمة",
    "Ajouter un rappel de soins": "إضافة تذكير بالرعاية",
    "Enregistrer un poids": "تسجيل وزن",
    "Croissance, sevrage et suivi": "النمو والفطام والمتابعة",
    "Courbe de poids de la mesure sélectionnée": "منحنى وزن القياس المحدد",
    "Sélectionnez une mesure pour afficher la courbe": "حدد قياساً لعرض المنحنى",
    "Âge à la première IA et coûts saisis par génisse": "العمر عند أول تلقيح وتكاليف كل عجلة",
    "Génisse": "عجلة",
    "Naissance": "الولادة",
    "1re IA": "أول تلقيح",
    "Âge à l'IA (j)": "العمر عند التلقيح (يوم)",
    "Coûts enregistrés (DA)": "التكاليف المسجلة (دج)",
    "Âge à la première IA (naissance et IA saisies) : moyenne": "العمر عند أول تلقيح (حسب تواريخ الميلاد والتلقيح المسجلة): المتوسط",
    "Saisissez les dates de naissance et d'IA des génisses pour calculer l'âge à la première IA.": "أدخل تواريخ ميلاد العجلات وتلقيحها لحساب العمر عند أول تلقيح.",
    "Marge indicative par vache (mois de livraison avec production individuelle saisie)": "هامش تقديري لكل بقرة (أشهر التسليم التي سُجل فيها الإنتاج الفردي)",
    "Marge estimée (DA)": "الهامش التقديري (دج)",
    "Recettes lait (DA)": "إيرادات الحليب (دج)",
    "Coûts (DA)": "التكاليف (دج)",
    "Animal": "الحيوان",
    "Vache": "بقرة",
    "Catégorie": "الفئة",
    "Description": "الوصف",
    "Enregistrer un coût": "تسجيل تكلفة",
    "Enregistrer paiement laitier": "تسجيل تسليم / دفعة الحليب",
    "Paiements du centre laitier": "دفعات مركز الحليب",
    "Prix/L (DA)": "السعر/لتر (دج)",
    "Estimé (DA)": "التقدير (دج)",
    "Reçu (DA)": "المبلغ المستلم (دج)",
    "Transactions": "المعاملات",
    "Transactions": "المعاملات",
    "Classement indicatif des vaches à examiner avant réforme": "ترتيب إرشادي للأبقار التي تستحق التقييم قبل الاستبعاد",
    "Lait récent (L/j)": "الحليب مؤخراً (لتر/يوم)",
    "IA saisies": "التلقيحات المسجلة",
    "Santé": "الصحة",
    "Score d'attention": "مؤشر المتابعة",
    "Historique des modifications": "سجل التعديلات",
    "Avant": "قبل",
    "Après": "بعد",
    "Utilisateur": "المستخدم",
    "Utilisateur actif": "المستخدم الحالي",
    "Apparence": "المظهر",
    "Basculer entre thème clair et sombre": "التبديل بين الوضع الفاتح والداكن",
    "Langue": "اللغة",
    "Français": "الفرنسية",
    "Arabe": "العربية",
    "Notifications": "الإشعارات",
    "Bandeau de notification en haut de l'application": "إظهار إشعار أعلى التطبيق",
    "Notification Windows (zone de notification)": "إشعار Windows",
    "Effet sonore à chaque nouvelle alerte": "صوت عند كل تنبيه جديد",
    "Tester une notification": "اختبار إشعار",
    "Sauvegarde automatique": "النسخ الاحتياطي التلقائي",
    "Une copie quotidienne est conservée dans le dossier backups de la base.": "تُحفظ نسخة يومية في مجلد backups بجانب قاعدة البيانات.",
    "Dossier facultatif pour une seconde copie (USB / réseau)": "مجلد اختياري لنسخة إضافية (USB / الشبكة)",
    "Choisir…": "اختيار…",
    "Enregistrer les paramètres": "حفظ الإعدادات",
    "Valeurs par défaut": "الإعدادات الافتراضية",
    "À propos": "حول التطبيق",
    "Version 2.0": "الإصدار 2.0",
    "Utilisation de l'application": "كيفية استخدام التطبيق",
    "1. Tableau de bord": "١. لوحة المعلومات",
    "Consultez les effectifs, la production, les alertes et les indicateurs de reproduction. Cliquez sur une alerte pour voir les animaux concernés.": "راجع أعداد القطيع والإنتاج والتنبيهات ومؤشرات التكاثر. اضغط على التنبيه لعرض الحيوانات المعنية.",
    "2. Fiches des animaux": "٢. سجلات الحيوانات",
    "Ajoutez et modifiez les vaches, génisses et veaux dans leurs pages. Sélectionnez une vache pour consulter son historique, son lait et sa photo.": "أضف الأبقار والعجلات والعجول وعدّل بياناتها من صفحاتها. حدد بقرة لعرض سجلها وإنتاج الحليب وصورتها.",
    "3. Santé et reproduction": "٣. الصحة والتكاثر",
    "Enregistrez les soins, traitements, vaccinations, délais de retrait du lait, inséminations, diagnostics et vêlages. Un vêlage crée aussi la fiche du veau.": "سجل الرعاية والعلاجات واللقاحات وفترة سحب الحليب والتلقيح وفحوص الحمل والولادة. تؤدي الولادة إلى إنشاء سجل للعجل.",
    "4. Lait, ration et finances": "٤. الحليب والتغذية والمالية",
    "Saisissez la production par vache ou importez un CSV. Enregistrez les livraisons, paiements et dépenses pour consulter des estimations de marge.": "أدخل إنتاج كل بقرة أو استورد ملف CSV. سجل التسليمات والدفعات والمصاريف لمراجعة تقديرات الهامش.",
    "5. Tâches et croissance": "٥. المهام والنمو",
    "Planifiez les rappels du troupeau et suivez le poids, les soins, le sevrage et l'âge à la première insémination des génisses.": "خطط لتذكيرات القطيع وتابع الوزن والرعاية والفطام والعمر عند أول تلقيح للعجلات.",
    "6. Sauvegardes et annulation": "٦. النسخ الاحتياطي والتراجع",
    "Une sauvegarde quotidienne est créée automatiquement. La commande « Annuler » restaure la dernière modification enregistrée.": "يُنشأ نسخ احتياطي يومي تلقائياً. يعيد أمر «التراجع» آخر تعديل مسجل.",
    "Important": "مهم",
    "Les projections et classements sont indicatifs et dépendent des données saisies. Vérifiez les décisions de santé et de réforme avec un professionnel.": "التوقعات والتصنيفات إرشادية وتعتمد على البيانات المدخلة. استشر مختصاً بشأن قرارات الصحة والاستبعاد.",
    "Chargement de l'application…": "جارٍ تحميل التطبيق…",
    "Préparation de la base de données": "تهيئة قاعدة البيانات",
    "Chargement des pages": "تحميل الصفحات",
    "Presque prêt…": "أوشك التحميل على الانتهاء…",
    "Alerte insémination": "تنبيه التلقيح",
    "À diagnostiquer (vaches)": "أبقار بحاجة إلى فحص الحمل",
    "Tarissement proche": "اقتراب موعد التجفيف",
    "Vêlage proche": "اقتراب موعد الولادة",
    "Génisses à diagnostiquer": "عجلات بحاجة إلى فحص الحمل",
    "Génisses : vêlage proche": "اقتراب ولادة العجلات",
    "Sevrage proche (veaux)": "اقتراب فطام العجول",
    "Lait à écarter": "حليب يجب استبعاده",
    "Campagnes sanitaires à venir": "حملات صحية قادمة",
    "Retour en chaleur à vérifier": "تحقق من عودة الشبق",
    "Baisse soudaine de lait": "انخفاض مفاجئ في الحليب",
    "Tâches à faire aujourd'hui": "مهام مستحقة اليوم",
    "Aucune donnée": "لا توجد بيانات",
    "Date": "التاريخ",
    "N° vache": "رقم البقرة",
    "N° génisse": "رقم العجلة",
    "N° veau": "رقم العجل",
    "Race": "السلالة",
    "Dernier vêlage": "آخر ولادة",
    "Dernière IA": "آخر تلقيح",
    "Dernière IA fécondante": "آخر تلقيح ناجح",
    "Jours depuis vêlage": "الأيام منذ الولادة",
    "Jours depuis l'IA": "الأيام منذ التلقيح",
    "Nb IA": "عدد التلقيحات",
    "Vêlage prévu": "موعد الولادة المتوقع",
    "Tarissement prévu": "موعد التجفيف المتوقع",
    "Échéance": "تاريخ الاستحقاق",
    "Type d'événement": "نوع الحدث",
    "Début": "البداية",
    "Fin du retrait lait": "نهاية فترة سحب الحليب",
    "Campagne": "الحملة",
    "Type": "النوع",
    "Détails": "التفاصيل",
    "Animal / tâche": "الحيوان / المهمة",
    "Alerte": "التنبيه",
    "Date de naissance": "تاريخ الميلاد",
    "Sexe": "الجنس",
    "N° mère": "رقم الأم",
    "Sevrage prévu": "موعد الفطام المتوقع",
    "Poids (kg)": "الوزن (كغ)",
    "Mois": "الشهر",
    "Recettes lait (DA)": "إيرادات الحليب (دج)",
    "Coûts (DA)": "التكاليف (دج)",
    "Marge (DA)": "الهامش (دج)",
    "Date et heure": "التاريخ والوقت",
    "Table": "الجدول",
    "ID": "المعرّف",
    "Action": "الإجراء",
    "Avant": "قبل",
    "Après": "بعد",
    "Animal": "الحيوان",
    "Ajouter IA, chaleur, diagnostic ou vêlage": "إضافة تلقيح أو شبق أو فحص حمل أو ولادة",
    "Enregistrer IA, chaleur, diagnostic ou vêlage": "تسجيل تلقيح أو شبق أو فحص حمل أو ولادة",
    "Supprimer l'événement sélectionné": "حذف الحدث المحدد",
    "Date": "التاريخ",
    "Événement": "الحدث",
    "Taureau / semence": "الثور / السائل المنوي",
    "Inséminateur": "القائم بالتلقيح",
    "Résultat": "النتيجة",
    "Détails": "التفاصيل",
    "Résultats par taureau / semence": "النتائج حسب الثور / السائل المنوي",
    "Gestations confirmées": "حالات الحمل المؤكدة",
    "Taux observé": "النسبة المسجلة",
    "Résumé hebdomadaire": "الملخص الأسبوعي",
    "Tous les animaux": "كل الحيوانات",
    "Vêlage": "الولادة",
    "Insémination": "التلقيح",
    "Chaleur": "الشبق",
    "Avortement suspecté": "اشتباه بالإجهاض",
    "Diagnostic de gestation": "فحص الحمل",
    "Facile": "سهل",
    "Assisté": "بمساعدة",
    "Difficile": "صعب",
    "Césarienne": "عملية قيصرية",
    "Positive / gestante": "إيجابي / حامل",
    "Négative / non gestante": "سلبي / غير حامل",
    "Avortement suspecté": "اشتباه بالإجهاض",
    "Choisir une photo de la vache": "اختيار صورة البقرة",
    "Choisir une photo": "اختيار صورة",
    "Aucun événement enregistré.": "لا توجد أحداث مسجلة.",
    "Aucun relevé individuel pour cette vache.": "لا توجد قراءات فردية لهذه البقرة.",
    "Ajouter un relevé de lait": "إضافة قراءة حليب",
    "Production laitière": "إنتاج الحليب",
    "Taux matière grasse": "نسبة الدهن",
    "Protéines": "البروتين",
    "Cellules somatiques": "الخلايا الجسدية",
    "Date": "التاريخ",
    "Litres": "لترات",
    "Oui": "نعم",
    "Non": "لا",
    "Enregistrer un événement sanitaire": "تسجيل حدث صحي",
    "Détails / traitement": "التفاصيل / العلاج",
    "Cellules somatiques": "الخلايا الجسدية",
    "Délai de retrait du lait": "فترة سحب الحليب",
    "Lait écarté jusqu'au": "يُستبعد الحليب حتى",
    "Aucun délai de retrait du lait actif aujourd'hui.": "لا توجد فترة سحب حليب سارية اليوم.",
    "Aucune notification pour le moment. 🎉": "لا توجد إشعارات حالياً. 🎉",
    "Tout effacer": "مسح الكل",
    "Paramètres enregistrés": "تم حفظ الإعدادات",
    "Saisie invalide": "إدخال غير صالح",
    "Enregistrer un relevé de lait": "تسجيل قراءة الحليب",
    "Choisir le dossier de copie": "اختيار مجلد النسخة",
    "Choisir…": "اختيار…",
    "Vêlage prévu": "موعد الولادة المتوقع",
    "Production laitière — 30 derniers jours": "إنتاج الحليب — آخر ٣٠ يوماً",
    "Production moyenne par mois": "متوسط الإنتاج الشهري",
    "Composition du troupeau": "توزيع القطيع",
    "Vêlages prévus — 6 prochains mois": "الولادات المتوقعة — الأشهر الستة القادمة",
    "Alertes par catégorie": "التنبيهات حسب الفئة",
    "Stade de lactation (jours depuis vêlage)": "مرحلة الإدرار (الأيام منذ الولادة)",
    "Lait livré — 30 derniers jours": "الحليب المسلّم — آخر ٣٠ يوماً",
    "Aucune vache enregistrée.": "لا توجد أبقار مسجلة.",
    "Fermer": "إغلاق",
    "Sélectionnez une tâche à terminer.": "حدد مهمة لإنهائها.",
    "Sélectionnez d'abord un événement.": "حدد حدثاً أولاً.",
    "Vache": "بقرة",
    "Génisse": "عجلة",
    "Veau": "عجل",
    "Troupeau": "القطيع",
    "Aliment": "علف",
    "Vétérinaire": "طبيب بيطري",
    "Insémination": "تلقيح",
    "Main-d'œuvre": "اليد العاملة",
    "Autre": "أخرى",
    "Vétérinaire": "طبيب بيطري",
    "Saisissez le numéro de l'animal pour affecter ce coût.": "أدخل رقم الحيوان لإسناد هذه التكلفة.",
    "Animal introuvable": "الحيوان غير موجود",
    "Type d'animal invalide": "نوع الحيوان غير صالح",
    "Échéance": "تاريخ الاستحقاق",
    "Vaches": "الأبقار",
    "Veaux": "العجول",
    "Génisses": "العجلات",
    "Lactation n°": "رقم الإدرار",
    "Date de naissance": "تاريخ الميلاد",
    "Poids": "الوزن",
    "Race (code)": "السلالة (الرمز)",
    "Observations": "ملاحظات",
    "Ajouter": "إضافة",
    "Rechercher": "بحث",
    "Imprimer": "طباعة",
    "Exporter": "تصدير",
    "Importer": "استيراد",
    "Modifier": "تعديل",
    "Supprimer": "حذف",
    "Confirmer": "تأكيد",
    "Première utilisation": "الاستخدام الأول",
    "La base est vide.\nVoulez-vous importer vos données depuis l'ancien classeur Excel ?": "قاعدة البيانات فارغة.\nهل تريد استيراد بياناتك من ملف Excel القديم؟",
    "Importer": "استيراد",
    "L'import REMPLACE les données actuelles (vaches, génisses, veaux, lait, aliments).\nContinuer ?": "سيؤدي الاستيراد إلى استبدال البيانات الحالية (الأبقار والعجلات والعجول والحليب والأعلاف).\nهل تريد المتابعة؟",
    "Import terminé": "اكتمل الاستيراد",
    "Annuler la dernière modification enregistrée ?": "هل تريد التراجع عن آخر تعديل مسجل؟",
    "Annulation impossible": "تعذر التراجع",
    "Aucune modification à annuler.": "لا توجد تعديلات للتراجع عنها.",
    "La dernière modification a été annulée.": "تم التراجع عن آخر تعديل.",
}

for french, arabic in {
    "N° de la vache": "رقم البقرة",
    "N° de la génisse": "رقم العجلة",
    "N° du veau": "رقم العجل",
    "Date de naissance": "تاريخ الميلاد",
    "Dernier vêlage": "آخر ولادة",
    "Vêlage précédent": "الولادة السابقة",
    "IA fécondante": "التلقيح الناجح",
    "1re chaleur": "أول شبق",
    "Date de tarissement": "تاريخ التجفيف",
    "Jours depuis vêlage": "الأيام منذ الولادة",
    "Vêlage prévu": "موعد الولادة المتوقع",
    "Gestation (j)": "مدة الحمل (يوم)",
    "Aucune donnée de production": "لا توجد بيانات إنتاج",
    "Moyenne du troupeau": "متوسط القطيع",
    "Aucun relevé individuel": "لا توجد قراءات فردية",
    "Lait livré": "الحليب المسلّم",
    "Quantité de lait": "كمية الحليب",
    "Litres livrés": "لترات مسلمة",
    "Prix / litre (DA)": "السعر / لتر (دج)",
    "Montant reçu (DA)": "المبلغ المستلم (دج)",
    "Enregistrer une livraison / paiement": "تسجيل تسليم / دفعة",
    "Type d'animal": "نوع الحيوان",
    "N° animal": "رقم الحيوان",
    "N° animal (laisser vide pour troupeau)": "رقم الحيوان (اتركه فارغاً للقطيع)",
    "N° animal (facultatif)": "رقم الحيوان (اختياري)",
    "ID animal": "معرّف الحيوان",
    "Titre": "العنوان",
    "Tâche": "المهمة",
    "Détails": "التفاصيل",
    "Date": "التاريخ",
    "Campagne sanitaire": "حملة صحية",
    "Type de campagne": "نوع الحملة",
    "Date de campagne": "تاريخ الحملة",
    "Sevrage": "الفطام",
    "Cliquez sur un panneau pour afficher la liste des animaux concernés (avec impression).": "اضغط على بطاقة لعرض قائمة الحيوانات المعنية وطباعتها.",
    "Aucun animal concerné pour le moment. 🎉": "لا توجد حيوانات معنية حالياً. 🎉",
    "Santé et traitements": "الصحة والعلاجات",
    "Maladies, traitements et suivi": "الأمراض والعلاجات والمتابعة",
    "Enregistrer un événement": "تسجيل حدث",
    "Calendrier des campagnes sanitaires": "جدول الحملات الصحية",
    "Planifier une campagne": "جدولة حملة",
    "Supprimer la campagne sélectionnée": "حذف الحملة المحددة",
    "Événement sanitaire": "حدث صحي",
    "Supprimer cet événement sanitaire ?": "هل تريد حذف هذا الحدث الصحي؟",
    "Supprimer cette campagne sanitaire ?": "هل تريد حذف هذه الحملة الصحية؟",
    "Supprimer cet événement de reproduction ?": "هل تريد حذف حدث التكاثر هذا؟",
    "Enregistrer un événement de reproduction": "تسجيل حدث تكاثر",
    "Coûts et rentabilité (DA)": "التكاليف والربحية (دج)",
    "Coût": "التكلفة",
    "Paiement laitier": "دفعة الحليب",
    "Les actions sont enregistrées localement. L'utilisateur actif est actuellement « owner ».": "تُسجل الإجراءات محلياً. المستخدم الحالي هو « owner ».",
    "Sélectionnez d'abord un événement.": "حدد حدثاً أولاً.",
    "Sélectionnez une tâche à terminer.": "حدد مهمة لإنهائها.",
    "Sélectionnez d'abord un(e) {noun} dans le tableau.": "حدد {noun} أولاً من الجدول.",
    "Supprimer ce(tte) {noun} ?": "هل تريد حذف {noun}؟",
    "Enregistrement impossible": "تعذر الحفظ",
    "Export terminé": "اكتمل التصدير",
    "Un relevé existant à la même date est remplacé ; laisser les litres vides le supprime.": "يُستبدل السجل الموجود في التاريخ نفسه؛ واترك كمية الحليب فارغة لحذفه.",
    "Cliquez sur une vache du tableau\npour voir son historique et sa production de lait.": "اضغط على بقرة في الجدول\nلعرض سجلها وإنتاج الحليب.",
    "Ajoutez ses litres pour suivre sa moyenne personnelle.": "أضف كمية الحليب لمتابعة متوسط إنتاجها.",
    "Imprimer la fiche de la vache": "طباعة سجل البقرة",
    "Photo": "الصورة",
    "Résumé annuel de la production laitière": "ملخص الإنتاج السنوي للحليب",
    "Année :": "السنة:",
    "Résumé annuel": "الملخص السنوي",
    "Importer traite CSV": "استيراد الحلب من CSV",
    "Import CSV impossible": "تعذر استيراد CSV",
    "Import CSV terminé": "اكتمل استيراد CSV",
    "Toutes les valeurs doivent être numériques.": "يجب أن تكون جميع القيم رقمية.",
    "Préparation de la base de données": "تهيئة قاعدة البيانات",
    "Chargement des pages": "تحميل الصفحات",
    "Presque prêt…": "أوشك التحميل على الانتهاء…",
    "Prêt": "جاهز",
    "Import impossible": "تعذر الاستيراد",
    "Sauvegarde impossible": "تعذر النسخ الاحتياطي",
    "Sauvegarde effectuée": "اكتمل النسخ الاحتياطي",
    "Sauvegarde automatique impossible": "تعذر النسخ الاحتياطي التلقائي",
    "Annulation": "التراجع",
    "Annulation impossible": "تعذر التراجع",
    "Aucune vache enregistrée.": "لا توجد أبقار مسجلة.",
    "Vêlage proche": "اقتراب موعد الولادة",
    "Ceci est une notification de test : bandeau, Windows et son.": "هذا إشعار تجريبي: شريط التطبيق وWindows والصوت.",
    "Test — Vêlage proche : 1234": "اختبار — اقتراب موعد الولادة: 1234",
    "Diagnostic, médicament ou observations": "التشخيص أو الدواء أو الملاحظات",
    "Cellules somatiques (cellules/ml), facultatif": "الخلايا الجسدية (خلية/مل)، اختياري",
    "Résultat / observations": "النتيجة / الملاحظات",
    "Facilité du vêlage": "سهولة الولادة",
    "N° du veau à créer / lier": "رقم العجل المراد إنشاؤه / ربطه",
    "Sexe du veau": "جنس العجل",
    "Poids du veau (kg)": "وزن العجل (كغ)",
    "N° à attribuer au veau": "الرقم المخصص للعجل",
    "Poids kg": "الوزن كغ",
    "Litres produits ce jour (ex. 24,5)": "لترات الحليب المنتجة اليوم (مثال: 24.5)",
    "cellules/ml": "خلية/مل",
    "Litres (jour)": "لترات (اليوم)",
    "Matière grasse (%)": "نسبة الدهن (%)",
    "Quantité de lait irréaliste (0 – 120 L).": "كمية الحليب غير واقعية (0 – 120 لتر).",
    "Les données de qualité doivent être positives.": "يجب أن تكون بيانات الجودة موجبة.",
    "Saisissez le comptage des cellules somatiques.": "أدخل عدد الخلايا الجسدية.",
    "Le comptage des cellules somatiques ne peut pas être négatif.": "لا يمكن أن يكون عدد الخلايا الجسدية سالباً.",
    "Date obligatoire.": "التاريخ مطلوب.",
    "Le poids du veau doit être compris entre 1 et 100 kg.": "يجب أن يتراوح وزن العجل بين 1 و100 كغ.",
    "Ajoutez ou sélectionnez d'abord un animal.": "أضف حيواناً أو حدده أولاً.",
    "Saisissez le numéro du veau pour créer sa fiche.": "أدخل رقم العجل لإنشاء سجله.",
    "Sélectionnez un événement.": "حدد حدثاً.",
    "Une vache doit être sélectionnée.": "يجب تحديد بقرة.",
    "Diagnostic, médicament ou observations": "التشخيص أو الدواء أو الملاحظات",
    "Ceci est une notification de test : bandeau, Windows et son.": "هذا إشعار تجريبي: شريط التطبيق وWindows والصوت.",
    "Le fichier sélectionné ne peut pas être lu comme une image.": "تعذرت قراءة الملف المحدد كصورة.",
    "Le délai de retrait ne peut pas être négatif.": "لا يمكن أن تكون فترة السحب سالبة.",
    "La fin du délai de retrait ne peut pas précéder la date de l'événement.": "لا يمكن أن يسبق تاريخ انتهاء فترة السحب تاريخ الحدث.",
    "Le poids doit être positif.": "يجب أن يكون الوزن موجباً.",
    "Le poids doit être compris entre 1 et 100 kg.": "يجب أن يتراوح الوزن بين 1 و100 كغ.",
    "N° de l'animal": "رقم الحيوان",
    "Type d'événement": "نوع الحدث",
    "Délai de retrait du lait": "فترة سحب الحليب",
    "Lait écarté jusqu'au": "يُستبعد الحليب حتى",
    "Taureau / semence": "الثور / السائل المنوي",
    "Inséminateur": "القائم بالتلقيح",
    "Résultat / observations": "النتيجة / الملاحظات",
    "N° du veau à créer / lier": "رقم العجل المراد إنشاؤه / ربطه",
    "Poids du veau (kg)": "وزن العجل (كغ)",
    "Relevé de lait — vache": "سجل الحليب — البقرة",
    "Litres (jour)": "لترات (اليوم)",
    "Matière grasse (%)": "نسبة الدهن (%)",
    "Sommaire": "ملخص",
    "Saisissez au moins 2 jours de production": "أدخل بيانات إنتاج يومين على الأقل",
    "Litres livrés / jour": "لترات الحليب المسلّمة / يوم",
    "L / vache / jour": "لتر / بقرة / يوم",
    "Effectif vide": "القطيع فارغ",
    "animaux": "حيوانات",
    "Aucun vêlage prévu": "لا توجد ولادات متوقعة",
    "Aucune alerte active 🎉": "لا توجد تنبيهات نشطة 🎉",
    "Aucune date de vêlage": "لا يوجد تاريخ ولادة",
    "Nombre de vaches": "عدد الأبقار",
    "Veaux femelles": "العجول الإناث",
    "Veaux mâles": "العجول الذكور",
    "0-60 j": "٠-٦٠ يوم",
    "60-120": "٦٠-١٢٠",
    "120-200": "١٢٠-٢٠٠",
    "200-305": "٢٠٠-٣٠٥",
    "> 305 j": "> ٣٠٥ يوم",
    "nouvelles alertes": "تنبيهات جديدة",
    "Ouvrez la cloche 🔔 pour le détail.": "افتح جرس الإشعارات 🔔 لعرض التفاصيل.",
    "nouveau": "جديد",
    "Reproduction": "التكاثر",
    "Jan": "ينا",
    "Fév": "فبر",
    "Mar": "مار",
    "Avr": "أبر",
    "Mai": "ماي",
    "Juin": "يون",
    "Juil": "يول",
    "Aoû": "أغس",
    "Sep": "سبت",
    "Oct": "أكت",
    "Nov": "نوف",
    "Déc": "ديس",
    "Janvier": "يناير",
    "Février": "فبراير",
    "Mars": "مارس",
    "Avril": "أبريل",
    "Mai": "مايو",
    "Juin": "يونيو",
    "Juillet": "يوليو",
    "Août": "أغسطس",
    "Septembre": "سبتمبر",
    "Octobre": "أكتوبر",
    "Novembre": "نوفمبر",
    "Décembre": "ديسمبر",
}.items():
    AR.setdefault(french, arabic)

for french, arabic in {
    "Préférences": "التفضيلات",
    "Sauvegarde": "نسخ احتياطي",
    "Rechercher…": "بحث…",
}.items():
    AR.setdefault(french, arabic)

for french, arabic in {
    "Parcs & catégories": "الحظائر والفئات",
    "Fiche animal": "بطاقة الحيوان",
    "Composition du troupeau par catégorie": "تكوين القطيع حسب الفئة",
    "Parc conseillé :": "الحظيرة المقترحة :",
    "Aucun animal enregistré.": "لا توجد حيوانات مسجلة.",
    "Parc sélectionné": "الحظيرة المحددة",
    "Sélectionnez un parc pour afficher les détails et déplacer un animal.": "حدد حظيرة لعرض التفاصيل ونقل حيوان.",
    "Animal à déplacer :": "الحيوان المراد نقله :",
    "Déplacer ici": "نقل إلى هنا",
    "Occupation": "الإشغال",
    "Effectif": "العدد",
    "Capacité": "السعة",
    "Code": "الرمز",
    "Nom": "الاسم",
    "C1 — Veaux (0–3 mois)": "C1 — عجول رضّع (٠-٣ أشهر)",
    "C2 — Génisses 1 (3–6 mois)": "C2 — عجول نامية ١ (٣-٦ أشهر)",
    "C3 — Génisses 2 (6–9 mois)": "C3 — عجول نامية ٢ (٦-٩ أشهر)",
    "C4 — Génisses (9–12 mois)": "C4 — عجلات حولية (٩-١٢ شهراً)",
    "C5 — Génisses ≥ 12 mois": "C5 — عجلات الاستبدال (١٢ شهراً فأكثر)",
    "C6 — Génisses gestantes": "C6 — عجلات حاملات",
    "COW — Vaches laitières": "أبقار الحلوب",
    "Identité et situation": "الهوية والحالة",
    "Courbe de poids (catégories et cible)": "منحنى الوزن (الفئات والهدف)",
    "GMQ par catégorie": "متوسط النمو اليومي حسب الفئة",
    "Généalogie (3 générations)": "الشجرة العائلية (٣ أجيال)",
    "Chronologie de reproduction": "سلسلة أحداث التكاثر",
    "Suppression impossible": "تعذر الحذف",
    "Déplacement": "النقل",
    "Déplacement impossible": "تعذر النقل",
    "Sélectionnez l'animal à déplacer.": "حدد الحيوان المراد نقله.",
    "Avortement": "إجهاض",
    "Position": "الموضع",
    "Naissance": "الولادة",
}.items():
    AR.setdefault(french, arabic)

for french, arabic in {
    "Exporter Excel": "تصدير إلى Excel",
    "Gravité": "درجة الخطورة",
    "Message": "الرسالة",
    "Terminée": "منتهية",
    "Ignorer": "تجاهل",
    "Réouvrir": "إعادة فتح",
    "Numéro": "الرقم",
    "Parc": "الحظيرة",
    "Sous cible": "دون الهدف",
    "OK": "سليم",
    "Saisissez au moins 2 pesées": "أدخل وزنيتين على الأقل",
}.items():
    AR.setdefault(french, arabic)

for french, arabic in {
    # -- Effectif (phase 10) ------------------------------------------------
    "Effectif du troupeau": "عدد القطيع",
    "Saisissez l'effectif mensuel par catégorie et les naissances prévues. Le calcul jour par jour ne lit que ces deux tables. Un comptage mensuel est considéré comme un instantané du début de mois.":
        "أدخل العدد الشهري حسب الفئة والولادات المتوقعة. يعتمد الحساب اليومي على هذين الجدولين فقط. يُعتبر العدد الشهري لقطة في بداية الشهر.",
    "Le calcul jour par jour ajoute les naissances prévues aux effectifs mensuels, puis fait vieillir chaque cohorte C1 → C2 → C3 → C4 → C5.":
        "يضيف الحساب اليومي الولادات المتوقعة إلى الأعداد الشهرية، ثم يقدّم كل مجموعة عبر C1 → C2 → C3 → C4 → C5.",
    "Mois :": "الشهر:",
    "Mois (AAAA-MM)": "الشهر (AAAA-MM)",
    "Ajouter un effectif": "إضافة عدد",
    "Modifier l'effectif": "تعديل العدد",
    "Importer un fichier CSV": "استيراد ملف CSV",
    "Importer un fichier Excel ou CSV": "استيراد ملف Excel أو CSV",
    "Le fichier Excel est vide.": "ملف Excel فارغ.",
    "Le fichier ne contient aucune ligne exploitable.": "الملف لا يحتوي على أي سطر قابل للاستخدام.",
    "Télécharger le modèle": "تنزيل النموذج",
    "Pré-remplir depuis les animaux": "تعبئة مسبقة من الحيوانات",
    "Effectif mensuel": "العدد الشهري",
    "Effectif mensuel par catégorie": "العدد الشهري حسب الفئة",
    "Naissances prévues": "الولادات المتوقعة",
    "Naissances prévues par date": "الولادات المتوقعة حسب التاريخ",
    "Effectif total": "العدد الإجمالي",
    "Effectif moyen": "العدد المتوسط",
    "Naissances dans le mois": "الولادات خلال الشهر",
    "Naissances prévues sur le mois": "الولادات المتوقعة خلال الشهر",
    "à la fin du mois": "في نهاية الشهر",
    "sur le mois": "خلال الشهر",
    "Évolution jour par jour": "التطور اليومي",
    "Effectif total jour par jour": "العدد الإجمالي يوماً بيوم",
    "Têtes": "رؤوس",
    "Contrôles et avertissements": "الفحوصات والتنبيهات",
    "Aucun avertissement : les données sont complètes.": "لا توجد تنبيهات: البيانات مكتملة.",
    "Phases de lactation des vaches enregistrées": "مراحل الإدرار للأبقار المسجلة",
    "Jours en lait": "أيام الإدرار",
    "Phase": "المرحلة",
    "Ajouter une naissance prévue": "إضافة ولادة متوقعة",
    "Modifier la naissance prévue": "تعديل الولادة المتوقعة",
    "Nombre de naissances": "عدد الولادات",
    "Supprimer cet effectif ?": "هل تريد حذف هذا العدد؟",
    "Supprimer cette naissance prévue ?": "هل تريد حذف هذه الولادة المتوقعة؟",
    "Sélectionnez d'abord un effectif.": "حدد عدداً أولاً.",
    "Sélectionnez d'abord une naissance prévue.": "حدد ولادة متوقعة أولاً.",
    "Modèle enregistré": "تم حفظ النموذج",
    "Le modèle d'effectif a été enregistré.": "تم حفظ نموذج العدد.",
    "Pré-remplissage terminé": "اكتملت التعبئة المسبقة",
    "Effectif pré-rempli depuis les animaux.": "تمت التعبئة المسبقة للعدد من الحيوانات.",
    "Remplacer l'effectif du mois courant par les animaux enregistrés ?":
        "هل تريد استبدال عدد الشهر الحالي بالحيوانات المسجلة؟",
    "Aucun animal enregistré : rien à pré-remplir.": "لا توجد حيوانات مسجلة: لا شيء للتعبئة.",
    "Impossible de lire le fichier CSV.": "تعذرت قراءة ملف CSV.",
    "Le fichier CSV est vide.": "ملف CSV فارغ.",
    "Aucun effectif saisi pour ce mois.": "لا يوجد عدد مسجل لهذا الشهر.",
    "Aucune naissance prévue.": "لا توجد ولادات متوقعة.",
    "Aucune donnée pour la période.": "لا توجد بيانات للفترة.",
    "Le mois doit être au format AAAA-MM.": "يجب أن يكون الشهر بصيغة AAAA-MM.",
    "L'effectif doit être un nombre entier positif.": "يجب أن يكون العدد عدداً صحيحاً موجباً.",
    "Le nombre de naissances doit être un nombre entier positif.":
        "يجب أن يكون عدد الولادات عدداً صحيحاً موجباً.",
    "Catégorie invalide.": "فئة غير صالحة.",
    "Date invalide.": "تاريخ غير صالح.",
    "Sélectionnez un mois.": "حدد شهراً.",
    "Saisissez au moins deux mois d'effectif": "أدخل شهرين على الأقل من العدد",
    "Pic de lactation": "ذروة الإدرار",
    "Lactation décroissante": "إدرار متناقص",
    "Tarissement": "التجفيف",
    "Pré-vêlage": "قبل الولادة",
    "Phase inconnue": "مرحلة غير معروفة",
    # -- avertissements du moteur d'effectif --------------------------------
    "Aucun effectif mensuel saisi.": "لم يتم إدخال أي عدد شهري.",
    "Mois sans effectif saisi : report du dernier mois connu.":
        "شهر بدون عدد مسجل: يتم ترحيل آخر شهر معروف.",
    "Aucun effectif de référence avant ce mois.": "لا يوجد عدد مرجعي قبل هذا الشهر.",
    "Catégories sans effectif pour ce mois (report ou zéro).":
        "فئات بدون عدد لهذا الشهر (ترحيل أو صفر).",
    "Catégorie inconnue.": "فئة غير معروفة.",
    "Effectif négatif ou invalide.": "عدد سالب أو غير صالح.",
    "Mois invalide.": "شهر غير صالح.",
    "Date de naissance prévue manquante ou invalide.": "تاريخ ولادة متوقعة مفقود أو غير صالح.",
    "Nombre de naissances prévues manquant ou invalide.": "عدد الولادات المتوقعة مفقود أو غير صالح.",
    "Naissance prévue hors de la période analysée.": "ولادة متوقعة خارج الفترة المحللة.",
    "Naissances prévues sans effectif de base.": "ولادات متوقعة بدون عدد أساسي.",
    "Les bornes de la période sont obligatoires.": "حدود الفترة مطلوبة.",
    "La fin de la période ne peut pas précéder son début.": "لا يمكن أن تسبق نهاية الفترة بدايتها.",
    # -- exports PDF / Excel ------------------------------------------------
    "Rapport": "تقرير",
    "Comparaison": "مقارنة",
    "Période": "الفترة",
    "jours": "أيام",
    "du": "من",
    "au": "إلى",
    "Indicateur": "المؤشر",
    "Valeur": "القيمة",
    "Période précédente": "الفترة السابقة",
    "Écart": "الفرق",
    "Tendance": "الاتجاه",
    "meilleure": "أفضل",
    "pire": "أسوأ",
    "mensuel": "شهري",
    "semestriel": "نصف سنوي",
    "annuel": "سنوي",
    "Structure du troupeau": "بنية القطيع",
    "Alimentation": "التغذية",
    "Croissance (GMQ par catégorie)": "النمو (متوسط النمو اليومي حسب الفئة)",
    "Coûts et marge": "التكاليف والهامش",
    "Occupation des parcs": "إشغال الحظائر",
    "Alertes ouvertes": "التنبيهات المفتوحة",
    "Comparaison avec la période précédente": "المقارنة مع الفترة السابقة",
}.items():
    AR.setdefault(french, arabic)

NAV = {
    "Tableau de bord": "لوحة المعلومات",
    "Vaches & reproduction": "الأبقار والتكاثر",
    "Effectif": "عدد القطيع",
    "Génisses": "العجلات",
    "Veaux": "العجول",
    "Production laitière": "إنتاج الحليب",
    "Rationnement": "التغذية",
    "Santé": "الصحة",
    "Reproduction avancée": "التكاثر المتقدم",
    "Tâches": "المهام",
    "Coûts de production": "تكاليف الإنتاج",
    "Rapports": "التقارير",
    "Rapports et comparaison": "التقارير والمقارنة",
    "Coûts et rentabilité": "التكاليف والربحية",
    "Croissance": "النمو",
    "Parcs & catégories": "الحظائر والفئات",
    "Fiche animal": "بطاقة الحيوان",
    "Alertes": "التنبيهات",
    "Historique": "سجل التغييرات",
    "À propos": "حول التطبيق",
    "Paramètres": "الإعدادات",
    "Importer depuis Excel": "استيراد من Excel",
    "Sauvegarder la base": "نسخ قاعدة البيانات احتياطياً",
    "Annuler la dernière modification": "التراجع عن آخر تعديل",
}


_ARABIC_TO_LATIN_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _translate(text: str, language: str) -> str:
    if language != "ar":
        return text
    if text in AR:
        return AR[text]
    for french, arabic in AR.items():
        prefix = french + " — "
        if text.startswith(prefix):
            tail = text[len(french):].replace("animal(aux)", "حيوان")
            return arabic + tail

    match = re.fullmatch(r"Vache (.+) : (\d+) jours après vêlage, sans chaleur ni insémination\.", text)
    if match:
        return f"البقرة {match[1]}: مضى {match[2]} يوماً على الولادة دون شبق أو تلقيح."
    match = re.fullmatch(r"Vache (.+) : dernière IA le (.+) \((\d+) j\) — diagnostic de gestation à faire\.", text)
    if match:
        return f"البقرة {match[1]}: آخر تلقيح بتاريخ {match[2]} (منذ {match[3]} يوماً) — يجب فحص الحمل."
    match = re.fullmatch(r"Génisse (.+) : dernière IA le (.+) \((\d+) j\) — diagnostic à faire\.", text)
    if match:
        return f"العجلة {match[1]}: آخر تلقيح بتاريخ {match[2]} (منذ {match[3]} يوماً) — يجب فحص الحمل."
    match = re.fullmatch(r"(Vache|Génisse) (.+) : (tarissement|vêlage) prévu le (.+) \((.+)\)\.", text)
    if match:
        animal = "البقرة" if match[1] == "Vache" else "العجلة"
        event = "موعد التجفيف" if match[3] == "tarissement" else "موعد الولادة"
        when = match[5]
        days = re.fullmatch(r"dans (\d+) j", when)
        if days:
            when = f"خلال {days[1]} يوماً"
        else:
            days = re.fullmatch(r"en retard de (\d+) j", when)
            if days:
                when = f"متأخر {days[1]} يوماً"
        return f"{animal} {match[2]}: {event} المتوقع في {match[4]} ({when})."
    match = re.fullmatch(r"Veau (.+) : sevrage prévu le (.+) \((.+)\)\.", text)
    if match:
        when = match[3]
        days = re.fullmatch(r"dans (\d+) j", when)
        if days:
            when = f"خلال {days[1]} يوماً"
        else:
            days = re.fullmatch(r"en retard de (\d+) j", when)
            if days:
                when = f"متأخر {days[1]} يوماً"
        return f"العجل {match[1]}: موعد الفطام المتوقع في {match[2]} ({when})."
    match = re.fullmatch(r"Lait de (.+) à écarter jusqu'au (.+) \(événement du (.+)\)\.", text)
    if match:
        return f"يجب استبعاد حليب {match[1]} حتى {match[2]} (حدث بتاريخ {match[3]})."
    match = re.fullmatch(r"Vache (.+) : surveiller un retour en chaleur environ 21 jours après l'IA\.", text)
    if match:
        return f"البقرة {match[1]}: راقب عودة الشبق بعد نحو ٢١ يوماً من التلقيح."
    match = re.fullmatch(r"Vache (.+) : production passée de (.+) à (.+) L \((.+) de baisse\)\.", text)
    if match:
        return f"البقرة {match[1]}: انخفض الإنتاج من {match[2]} إلى {match[3]} لتر (انخفاض {match[4]})."
    match = re.fullmatch(r"(.+) : avortement suspecté le (.+)\.", text)
    if match:
        return f"{match[1]}: اشتباه بالإجهاض بتاريخ {match[2]}."
    match = re.fullmatch(r"(.+) : (.+) le (.+) \((.+)\)\.", text)
    if match:
        return f"{match[1]}: {AR.get(match[2], match[2])} بتاريخ {match[3]} ({match[4]})."
    match = re.fullmatch(r"Tâche en retard ou à faire aujourd'hui : (.+) \((.+)\)\.", text)
    if match:
        return f"مهمة متأخرة أو مستحقة اليوم: {match[1]} ({match[2]})."
    return text


def translated(text: str, language: str) -> str:
    """Traduit un libellé source français.

    L'arabe utilise les chiffres latins (0-9), comme le demande la charte de
    l'application : les traductions existantes peuvent contenir des chiffres
    arabes, ils sont normalisés ici de façon centralisée.
    """
    result = _translate(text, language)
    return result.translate(_ARABIC_TO_LATIN_DIGITS) if language == "ar" else result


def format_decimal(value, language: str = "fr", digits: int = 2) -> str:
    """Nombre décimal lisible : virgule en français, point en arabe.

    Les chiffres restent latins (0-9) dans les deux langues ; les milliers sont
    séparés par une espace insécable fine (espace simple ici, plus sûre à
    l'export).
    """
    text = f"{float(value):,.{digits}f}".replace(",", " ")
    return text.replace(".", ",") if language == "fr" else text


def apply_language(root: QWidget, language: str) -> None:
    if Qt is None:
        raise RuntimeError("PyQt6 est requis pour apply_language().")
    direction = (Qt.LayoutDirection.RightToLeft if language == "ar"
                 else Qt.LayoutDirection.LeftToRight)
    root.setLayoutDirection(direction)

    def update_text(widget, getter, setter, source_property="translationSource"):
        rendered_property = source_property + "Rendered"
        source = widget.property(source_property)
        rendered = widget.property(rendered_property)
        current = getter()
        if source is None or (rendered is not None and current != rendered):
            source = current
            widget.setProperty(source_property, source)
        result = translated(source, language)
        setter(result)
        widget.setProperty(rendered_property, result)

    for widget in root.findChildren(QWidget):
        widget.setLayoutDirection(direction)
        if isinstance(widget, QLabel):
            update_text(widget, widget.text, widget.setText)
        elif FluentComboBox is not None and isinstance(widget, FluentComboBox):
            previous_signals_blocked = widget.blockSignals(True)
            sources = getattr(widget, "_translation_items_source", [])
            rendered_items = getattr(widget, "_translation_items_rendered", [])
            new_sources, new_rendered = [], []
            try:
                for index in range(widget.count()):
                    current = widget.itemText(index)
                    source = sources[index] if index < len(sources) else None
                    rendered = rendered_items[index] if index < len(rendered_items) else None
                    if source is None or (rendered is not None and current != rendered):
                        source = current
                    result = translated(source, language)
                    widget.setItemText(index, result)
                    new_sources.append(source)
                    new_rendered.append(result)
                widget._translation_items_source = new_sources
                widget._translation_items_rendered = new_rendered
            finally:
                widget.blockSignals(previous_signals_blocked)
        elif isinstance(widget, QComboBox):
            for index in range(widget.count()):
                source = widget.itemData(index, Qt.ItemDataRole.UserRole + 1)
                rendered = widget.itemData(index, Qt.ItemDataRole.UserRole + 2)
                current = widget.itemText(index)
                if source is None or (rendered is not None and current != rendered):
                    source = current
                    widget.setItemData(index, source, Qt.ItemDataRole.UserRole + 1)
                result = translated(source, language)
                widget.setItemText(index, result)
                widget.setItemData(index, result, Qt.ItemDataRole.UserRole + 2)
        elif isinstance(widget, QAbstractButton):
            update_text(widget, widget.text, widget.setText)
            tooltip = widget.toolTip()
            if tooltip:
                update_text(widget, widget.toolTip, widget.setToolTip, "tooltipTranslationSource")
        elif isinstance(widget, QLineEdit):
            update_text(widget, widget.placeholderText, widget.setPlaceholderText, "placeholderTranslationSource")
        elif isinstance(widget, QTableWidget):
            for column in range(widget.columnCount()):
                item = widget.horizontalHeaderItem(column)
                if item:
                    source = item.data(Qt.ItemDataRole.UserRole + 1)
                    rendered = item.data(Qt.ItemDataRole.UserRole + 2)
                    if source is None or (rendered is not None and item.text() != rendered):
                        source = item.text()
                        item.setData(Qt.ItemDataRole.UserRole + 1, source)
                    result = translated(source, language)
                    item.setText(result)
                    item.setData(Qt.ItemDataRole.UserRole + 2, result)
            for row in range(widget.rowCount()):
                for column in range(widget.columnCount()):
                    item = widget.item(row, column)
                    if item:
                        source = item.data(Qt.ItemDataRole.UserRole + 1)
                        rendered = item.data(Qt.ItemDataRole.UserRole + 2)
                        if source is None or (rendered is not None and item.text() != rendered):
                            source = item.text()
                            item.setData(Qt.ItemDataRole.UserRole + 1, source)
                        result = translated(source, language)
                        item.setText(result)
                        item.setData(Qt.ItemDataRole.UserRole + 2, result)
