# Copyright (C) 2026 Jhonatan Chilet
# SPDX-License-Identifier: GPL-3.0-only
# RiegoLibre: software libre; ver los archivos LICENSE y NOTICE (autoría y condiciones adicionales).
"""Elementos de interfaz compartidos por las ventanas de RiegoLibre."""

from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox,
                                 QHBoxLayout, QLabel, QRadioButton, QSpinBox)

from ..nucleo import CriteriosDiseno
from ..nucleo.base_datos import cinta_con_presion, cintas_activas, cintas_disponibles

try:
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
    from matplotlib.figure import Figure
except ImportError:  # QGIS sin matplotlib: se muestran solo los resultados en texto
    FigureCanvasQTAgg = None
    Figure = None

M_POR_BAR = 10.197


def spin(minimo, maximo, valor, paso, decimales=2, sufijo=""):
    control = QDoubleSpinBox()
    control.setRange(minimo, maximo)
    control.setDecimals(decimales)
    control.setSingleStep(paso)
    control.setValue(valor)
    if sufijo:
        control.setSuffix(f" {sufijo}")
    return control


def spin_diametros_por_rama(valor=0):
    """Número de diámetros del portalateral por velocidad (el «Number of Submain Sizes» de IRRICAD)."""
    control = QSpinBox()
    control.setRange(0, 8)
    control.setSpecialValueText("Todos")
    control.setValue(valor)
    control.setToolTip(
        "Diámetros distintos como máximo en cada rama del portalateral, consecutivos en la serie desde el de la "
        "válvula: con 90 mm en la entrada y 3 diámetros, 90, 75 y 63 mm. «Todos» baja hasta el menor diámetro "
        "de la serie (p. ej. 1½\").")
    return control


def combo():
    """Lista desplegable que no ensancha el panel con nombres largos."""
    control = QComboBox()
    control.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    control.setMinimumContentsLength(18)
    control.currentTextChanged.connect(control.setToolTip)
    return control


def descripcion_emisor(e):
    if e.autocompensado:
        return (f"Autocompensado: {e.caudal_nominal_lh:g} L/h entre {e.presion_compensacion_m:g} "
                f"y {e.presion_max_m:g} m · CV {e.cv:g}")
    return (f"q = {e.k:.4f}·h^{e.exponente:g}  ({e.caudal_nominal_lh:g} L/h a "
            f"{e.presion_nominal_m:g} m) · CV {e.cv:g}")


def html_estado(cumple):
    if cumple:
        return "<span style='color:#2e7d32'><b>✔ Cumple</b></span>"
    return "<span style='color:#c62828'><b>✘ No cumple</b></span>"


def html_tabla(filas):
    html = ["<table cellpadding='3'>"]
    html += [f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in filas]
    html.append("</table>")
    return "".join(html)


def html_avisos(avisos):
    if not avisos:
        return ""
    return "<p style='color:#c62828'>" + "<br>".join("⚠ " + a for a in avisos) + "</p>"


def enlazar_cintas(combo_tuberia, tuberias, combo_emisor, emisores, spin_espaciamiento):
    """Laterales con gotero integrado de la base de datos (cintas, mangueras con gotero).

    Al elegir uno como tubería quedan fijados su emisor y su espaciamiento, como en IRRICAD.
    Sus emisores no se ofrecen para las tuberías sin gotero.
    """
    cintas = cintas_activas()
    if not cintas:
        return
    indice_emisor = {e.nombre: i for i, e in enumerate(emisores)}
    de_cinta = {i for i, e in enumerate(emisores) if e.nombre in cintas}
    sueltos = [i for i in range(len(emisores)) if i not in de_cinta]
    modelo = combo_emisor.model()
    for i in de_cinta:
        combo_emisor.view().setRowHidden(i, True)
        modelo.item(i).setEnabled(False)

    def al_cambiar_tuberia(indice):
        cinta = cintas.get(tuberias[indice].nombre) if 0 <= indice < len(tuberias) else None
        integrado = cinta is not None and cinta.nombre in indice_emisor
        combo_emisor.setEnabled(not integrado)
        if integrado:
            combo_emisor.setCurrentIndex(indice_emisor[cinta.nombre])
            spin_espaciamiento.setValue(cinta.espaciamiento_m)
        elif combo_emisor.currentIndex() in de_cinta and sueltos:
            combo_emisor.setCurrentIndex(sueltos[0])

    combo_tuberia.currentIndexChanged.connect(al_cambiar_tuberia)
    al_cambiar_tuberia(combo_tuberia.currentIndex())


class GrupoLaterales(QGroupBox):
    """Tubería, emisor y espaciamiento de los laterales.

    Las ventanas pueden añadir más filas a `formulario`.
    """

    def __init__(self, tuberias, emisores, titulo="Laterales"):
        super().__init__(titulo)
        self.tuberias, self.emisores = tuberias, emisores
        self.formulario = QFormLayout(self)
        self.combo_tuberia = combo()
        for t in tuberias:
            self.combo_tuberia.addItem(f"{t.nombre}  (DI {t.diametro_interior_mm:.1f} mm)")
        self.formulario.addRow("Tubería:", self.combo_tuberia)

        self.combo_emisor = combo()
        for e in emisores:
            self.combo_emisor.addItem(e.nombre)
        self.combo_emisor.currentIndexChanged.connect(self._actualizar_emisor)
        self.formulario.addRow("Emisor:", self.combo_emisor)
        self.etiqueta_emisor = QLabel()
        self.etiqueta_emisor.setWordWrap(True)
        self.formulario.addRow("", self.etiqueta_emisor)

        self.spin_espaciamiento = spin(0.05, 10, 0.30, 0.05, sufijo="m")
        self.formulario.addRow("Espaciamiento entre emisores:", self.spin_espaciamiento)
        self.spin_primer = spin(0.0, 10, 0.30, 0.05, sufijo="m")
        self.formulario.addRow("Distancia al primer emisor:", self.spin_primer)
        self._actualizar_emisor()
        enlazar_cintas(self.combo_tuberia, tuberias, self.combo_emisor, emisores, self.spin_espaciamiento)

    def _actualizar_emisor(self):
        self.etiqueta_emisor.setText(descripcion_emisor(self.emisor()))

    def tuberia(self):
        return self.tuberias[self.combo_tuberia.currentIndex()]

    def emisor(self):
        return self.emisores[self.combo_emisor.currentIndex()]


class GrupoCinta(QGroupBox):
    """La cinta (lateral con gotero integrado) de un bloque de goteo, como «Tape» del bloque de cinta.

    Una sola lista con las cintas de la base de datos (o las genéricas si no hay base): el emisor, el diámetro y
    el espaciamiento son los de la cinta y se muestran en solo lectura. La presión de entrada de diseño es la de
    la cinta salvo que se cambie. Los lotes de antes, con emisor y tubería sueltos, se conservan como estaban
    mientras no se elija una cinta (`antiguo`).
    """

    def __init__(self, titulo="Cinta"):
        super().__init__(titulo)
        self.cintas = list(cintas_disponibles().values())
        self.antiguo = None  # (tubería, emisor, espaciamiento) de un lote de antes
        self.formulario = QFormLayout(self)
        self.combo_cinta = combo()
        for c in self.cintas:
            self.combo_cinta.addItem(c.nombre)
        self.combo_cinta.setPlaceholderText("Elija una cinta")
        self.formulario.addRow("Cinta:", self.combo_cinta)
        self.etiqueta_cinta = QLabel()
        self.etiqueta_cinta.setWordWrap(True)
        self.formulario.addRow(self.etiqueta_cinta)
        self.etiqueta_aviso = QLabel()
        self.etiqueta_aviso.setWordWrap(True)
        self.formulario.addRow(self.etiqueta_aviso)
        if not self.cintas:
            self.etiqueta_aviso.setText("La base de datos no tiene cintas: agréguelas en la base de datos de "
                                        "materiales (pestaña «Laterales con gotero»).")

        self.spin_presion = spin(0.5, 100, 10.0, 0.5, decimales=1, sufijo="m")
        self.spin_presion.setToolTip("Presión de entrada de diseño de los laterales: con ella se fija el caudal "
                                     "nominal de los emisores no autocompensados.")
        self.check_presion = QCheckBox("la de la cinta")
        self.check_presion.setChecked(True)
        fila = QHBoxLayout()
        fila.addWidget(self.spin_presion, 1)
        fila.addWidget(self.check_presion)
        self.formulario.addRow("Presión de entrada:", fila)
        self.spin_primer = spin(0.0, 10, 0.15, 0.05, sufijo="m")
        self.formulario.addRow("Distancia al primer emisor:", self.spin_primer)

        self.combo_cinta.currentIndexChanged.connect(self._actualizar)
        self.check_presion.toggled.connect(self._actualizar)
        self.spin_presion.valueChanged.connect(self._mostrar)
        self._actualizar()

    def cinta_base(self):
        """La cinta elegida, tal como está en la base de datos (None si no hay)."""
        i = self.combo_cinta.currentIndex()
        return self.cintas[i] if 0 <= i < len(self.cintas) else None

    def presion_propia(self):
        """La presión de entrada escrita en el bloque, o None si es la de la cinta."""
        return None if self.check_presion.isChecked() else self.spin_presion.value()

    def cinta(self):
        """La cinta elegida con la presión de entrada del bloque (None si no hay)."""
        cinta = self.cinta_base()
        return None if cinta is None else cinta_con_presion(cinta, self.presion_propia())

    def tuberia(self):
        cinta = self.cinta()
        if cinta is None:
            if self.antiguo is None:
                raise ValueError("Elija una cinta.")
            return self.antiguo[0]
        return cinta.tuberia()

    def emisor(self):
        cinta = self.cinta()
        if cinta is None:
            if self.antiguo is None:
                raise ValueError("Elija una cinta.")
            return self.antiguo[1]
        return cinta.emisor()

    def espaciamiento(self):
        cinta = self.cinta_base()
        if cinta is None:
            return self.antiguo[2] if self.antiguo is not None else 0.3
        return cinta.espaciamiento_m

    def poner(self, nombre_cinta, presion=None, antiguo=None):
        """Elige la cinta por su nombre; sin cinta, `antiguo` = (tubería, emisor, espaciamiento) de un lote de
        antes, que se conserva hasta que se elija una."""
        indice = next((i for i, c in enumerate(self.cintas) if c.nombre == nombre_cinta), -1)
        self.antiguo = antiguo if indice < 0 else None
        if indice < 0 and nombre_cinta:
            self.etiqueta_aviso.setText(f"La cinta «{nombre_cinta}» no está en la base de datos: elija otra.")
        elif self.antiguo is not None:
            t, e, s = self.antiguo
            self.etiqueta_aviso.setText(f"Este lote usa el emisor suelto «{e.nombre}» con la tubería "
                                        f"«{t.nombre}», cada {s:g} m. Se conserva mientras no elija una cinta.")
        self.check_presion.setChecked(presion is None)
        if presion is not None:
            self.spin_presion.setValue(float(presion))
        if indice < 0 and (self.antiguo is not None or nombre_cinta):
            self.combo_cinta.setCurrentIndex(-1)
        elif indice >= 0:
            self.combo_cinta.setCurrentIndex(indice)
        self._actualizar()

    def _actualizar(self):
        cinta = self.cinta_base()
        if cinta is not None:
            self.antiguo = None
            if self.check_presion.isChecked():
                self.spin_presion.blockSignals(True)
                self.spin_presion.setValue(cinta.presion_entrada_m)
                self.spin_presion.blockSignals(False)
        self.spin_presion.setEnabled(cinta is not None and not self.check_presion.isChecked())
        self.check_presion.setEnabled(cinta is not None)
        self.etiqueta_aviso.setVisible(cinta is None and bool(self.etiqueta_aviso.text()))
        self._mostrar()

    def _mostrar(self):
        cinta = self.cinta()
        if cinta is None:
            self.etiqueta_cinta.setText("")
            return
        e = cinta.emisor()
        texto = (f"{descripcion_emisor(e)}<br>Cada {cinta.espaciamiento_m:g} m · DI {cinta.diametro_interior_mm:g} mm"
                 f" · {cinta.caudal_por_metro_lhm * 100:.1f} L/h por 100 m")
        if cinta.presion_nominal_m:
            texto += f" · presión admisible {cinta.presion_nominal_m:g} m"
        self.etiqueta_cinta.setText(texto)


class ComboTuberiaPortalateral(QComboBox):
    """Tuberías de portalateral, con la opción de selección automática en primer lugar."""

    AUTOMATICA = -1

    def __init__(self, tuberias):
        super().__init__()
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(18)
        self.currentTextChanged.connect(self.setToolTip)
        self.tuberias = tuberias
        self.addItem("Automática (menor diámetro que cumple)", self.AUTOMATICA)
        for i, t in enumerate(tuberias):
            self.addItem(f"{t.nombre}  (DI {t.diametro_interior_mm:.1f} mm)", i)

    def tuberia(self):
        """Tubería elegida, o None si la selección es automática."""
        indice = self.currentData()
        return None if indice == self.AUTOMATICA else self.tuberias[indice]

    def elegir(self, tuberia):
        self.setCurrentIndex(self.findData(self.tuberias.index(tuberia)))


class ComboDiametros(QComboBox):
    """Número máximo de diámetros del portalateral (más de uno: telescópico)."""

    def __init__(self):
        super().__init__()
        self.addItem("Uno (uniforme)", 1)
        self.addItem("Hasta dos (telescópico)", 2)
        self.addItem("Hasta tres (telescópico)", 3)
        self.setToolTip("Portalateral telescópico: la tubería de la entrada es la que cumpliría sola; "
                        "hacia el final, donde el caudal es menor, se reduce el diámetro mientras se "
                        "sigan cumpliendo los criterios.")

    def maximo(self):
        return self.currentData()


class GrupoCriterios(QGroupBox):
    """Modo de cálculo, fórmula de pérdidas y criterios de diseño de la subunidad."""

    def __init__(self, titulo="Criterios de diseño"):
        super().__init__(titulo)
        formulario = QFormLayout(self)
        self.radio_requerida = QRadioButton("Calcular la presión de entrada necesaria")
        self.radio_conocida = QRadioButton("Presión de entrada conocida:")
        self.radio_requerida.setChecked(True)
        self.radio_requerida.toggled.connect(self._actualizar_modo)
        formulario.addRow(self.radio_requerida)
        fila = QHBoxLayout()
        self.spin_presion = spin(0.5, 150, 15, 0.5, sufijo="m")
        fila.addWidget(self.radio_conocida)
        fila.addWidget(self.spin_presion)
        formulario.addRow(fila)

        self.combo_metodo = QComboBox()
        self.combo_metodo.addItem("Darcy-Weisbach", "darcy")
        self.combo_metodo.addItem("Hazen-Williams", "hazen")
        formulario.addRow("Fórmula de pérdidas:", self.combo_metodo)
        self.spin_variacion = spin(1, 50, 10, 1, decimales=1, sufijo="%")
        self.spin_variacion.setToolTip("Variación de caudal entre todos los emisores de la subunidad.")
        formulario.addRow("Variación de caudal admisible:", self.spin_variacion)
        self.spin_velocidad = spin(0.3, 5, 1.5, 0.1, sufijo="m/s")
        formulario.addRow("Velocidad máxima en portalateral:", self.spin_velocidad)
        self.spin_presion_max = spin(0, 150, 0, 1, decimales=1, sufijo="m")
        self.spin_presion_max.setSpecialValueText("sin límite")
        formulario.addRow("Presión de entrada máxima:", self.spin_presion_max)
        self._actualizar_modo()

    def _actualizar_modo(self):
        self.spin_presion.setEnabled(self.radio_conocida.isChecked())

    def metodo(self):
        return self.combo_metodo.currentData()

    def presion_conocida(self):
        return self.spin_presion.value() if self.radio_conocida.isChecked() else None

    def criterios(self):
        return CriteriosDiseno(
            variacion_caudal_max=self.spin_variacion.value() / 100,
            velocidad_max_ms=self.spin_velocidad.value(),
            presion_entrada_max_m=self.spin_presion_max.value() or None,
        )
