from django import forms
from .models import Producto, CategoriaProducto, Marca, InventarioAjuste, ConfiguracionTienda, CodigoPromocional

class ProductoForm(forms.ModelForm):
    """Formulario para crear y editar productos"""
    
    class Meta:
        model = Producto
        fields = [
            'categoria', 'marca', 'codigo_unico', 'nombre', 'descripcion',
            'precio_compra', 'precio_venta', 'descuento_especial_porcentaje', 'stock_actual', 'stock_minimo',
            'incluye_iva', 'es_editable', 'activo', 'es_destacado', 'ubicacion_almacen', 
            'imagen', 'imagen_2', 'imagen_3'
        ]
        widgets = {
            'categoria': forms.Select(attrs={'class': 'form-select'}),
            'marca': forms.Select(attrs={'class': 'form-select'}),
            'codigo_unico': forms.TextInput(attrs={'class': 'form-control'}),
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'precio_compra': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'precio_venta': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'descuento_especial_porcentaje': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0', 'max': '100', 'placeholder': '0.00'}),
            'stock_actual': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
            'stock_minimo': forms.NumberInput(attrs={'class': 'form-control', 'min': '0'}),
            'incluye_iva': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'es_editable': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'activo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'es_destacado': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'ubicacion_almacen': forms.TextInput(attrs={'class': 'form-control'}),
            'imagen': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'imagen_2': forms.ClearableFileInput(attrs={'class': 'form-control'}),
            'imagen_3': forms.ClearableFileInput(attrs={'class': 'form-control'}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'descuento_especial_porcentaje' in self.fields:
            self.fields['descuento_especial_porcentaje'].required = False
        if 'es_destacado' in self.fields:
            self.fields['es_destacado'].required = False
        if 'descripcion' in self.fields:
            self.fields['descripcion'].required = False
        if 'ubicacion_almacen' in self.fields:
            self.fields['ubicacion_almacen'].required = False

    def clean_codigo_unico(self):
        codigo = self.cleaned_data.get('codigo_unico')
        if not codigo:
            return codigo
        
        # Verificar si ya existe un producto con este código (excepto para ediciones)
        instance = getattr(self, 'instance', None)
        if instance and instance.pk:
            qs = Producto.objects.filter(codigo_unico=codigo).exclude(pk=instance.pk)
        else:
            qs = Producto.objects.filter(codigo_unico=codigo)
        
        if qs.exists():
            raise forms.ValidationError("Ya existe un producto con este código")
        return codigo
    
    def _validar_peso_imagen(self, field_name):
        imagen = self.cleaned_data.get(field_name)
        if imagen and hasattr(imagen, 'size'):
            # Límite máximo de 10 MB antes de compresión
            max_size_bytes = 10 * 1024 * 1024
            if imagen.size > max_size_bytes:
                raise forms.ValidationError(f"La imagen no puede superar los 10 MB. El archivo actual pesa {round(imagen.size / (1024 * 1024), 2)} MB.")
        return imagen

    def clean_imagen(self):
        return self._validar_peso_imagen('imagen')

    def clean_imagen_2(self):
        return self._validar_peso_imagen('imagen_2')

    def clean_imagen_3(self):
        return self._validar_peso_imagen('imagen_3')

    def clean(self):
        cleaned_data = super().clean()
        precio_compra = cleaned_data.get('precio_compra')
        precio_venta = cleaned_data.get('precio_venta')
        
        if precio_compra and precio_venta and precio_venta < precio_compra:
            self.add_error('precio_venta', "El precio de venta no puede ser menor al precio de compra")
        
        return cleaned_data

class CategoriaProductoForm(forms.ModelForm):
    """Formulario para crear y editar categorías de productos"""
    
    class Meta:
        model = CategoriaProducto
        fields = ['nombre', 'codigo', 'descripcion', 'porcentaje_ganancia', 'activa', 'categoria_padre']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'codigo': forms.TextInput(attrs={'class': 'form-control'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'porcentaje_ganancia': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'activa': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'categoria_padre': forms.Select(attrs={'class': 'form-select'}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Excluir la categoría actual y sus hijos para evitar ciclos
        if self.instance.pk:
            descendientes = self.get_descendientes(self.instance)
            self.fields['categoria_padre'].queryset = CategoriaProducto.objects.exclude(
                pk__in=[self.instance.pk] + list(descendientes)
            )
    
    def get_descendientes(self, categoria):
        """Obtiene los IDs de todas las categorías descendientes"""
        descendientes = []
        for hijo in categoria.subcategorias.all():
            descendientes.append(hijo.pk)
            descendientes.extend(self.get_descendientes(hijo))
        return descendientes

class MarcaForm(forms.ModelForm):
    """Formulario para crear y editar marcas"""
    
    class Meta:
        model = Marca
        fields = ['nombre', 'descripcion', 'activa']
        widgets = {
            'nombre': forms.TextInput(attrs={'class': 'form-control'}),
            'descripcion': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'activa': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

class InventarioAjusteForm(forms.ModelForm):
    """Formulario para ajustes de inventario"""
    
    class Meta:
        model = InventarioAjuste
        fields = ['producto', 'tipo_ajuste', 'cantidad', 'motivo']
        widgets = {
            'producto': forms.Select(attrs={'class': 'form-select'}),
            'tipo_ajuste': forms.Select(attrs={'class': 'form-select'}),
            'cantidad': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'step': '0.01'}),
            'motivo': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Filtrar solo productos activos
        self.fields['producto'].queryset = Producto.objects.filter(activo=True)
        # Hacer motivo opcional
        self.fields['motivo'].required = False

    def clean_motivo(self):
        motivo = self.cleaned_data.get('motivo')
        if not motivo:
            return "Ajuste manual sin motivo especificado"
        return motivo

    def clean(self):
        cleaned_data = super().clean()
        tipo_ajuste = cleaned_data.get('tipo_ajuste')
        cantidad = cleaned_data.get('cantidad')
        producto = cleaned_data.get('producto')

        if tipo_ajuste and cantidad and producto:
            if tipo_ajuste == 'SALIDA':
                if producto.stock_actual < cantidad:
                    raise forms.ValidationError(
                        f"Stock insuficiente. Stock actual: {producto.stock_actual}, Salida solicitada: {cantidad}"
                    )
            elif tipo_ajuste == 'AJUSTE':
                if cantidad < 0:
                    raise forms.ValidationError("El stock resultante en un ajuste absoluto no puede ser negativo.")
        
        return cleaned_data

class ProductoSearchForm(forms.Form):
    """Formulario para búsqueda de productos"""
    
    busqueda = forms.CharField(
        required=False,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Buscar por nombre, código o descripción'
        })
    )
    
    categoria = forms.ModelChoiceField(
        queryset=CategoriaProducto.objects.filter(activa=True),
        required=False,
        empty_label="Todas las categorías",
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    
    marca = forms.ModelChoiceField(
        queryset=Marca.objects.filter(activa=True),
        required=False,
        empty_label="Todas las marcas",
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    
    stock_bajo = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={'class': 'form-check-input'})
    )
    
    activo = forms.ChoiceField(
        choices=[('', 'Todos'), ('1', 'Activos'), ('0', 'Inactivos')],
        required=False,
        widget=forms.Select(attrs={'class': 'form-select'})
    )


class ConfiguracionTiendaForm(forms.ModelForm):
    """Formulario para gestionar descuento global, precio mínimo y claves de API (Tienda, Groq AI, Resend Email)"""
    
    class Meta:
        model = ConfiguracionTienda
        fields = ['porcentaje_descuento_global', 'precio_minimo_descuento', 'descuento_activo', 'api_key_secret', 'groq_api_key', 'resend_api_key',
                  'whatsapp_verify_token', 'whatsapp_access_token', 'whatsapp_phone_id', 'whatsapp_waba_id', 'whatsapp_app_secret']
        widgets = {
            'porcentaje_descuento_global': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0', 'max': '100'}),
            'precio_minimo_descuento': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'descuento_activo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'api_key_secret': forms.TextInput(attrs={'class': 'form-control font-monospace', 'placeholder': 'Clave Secreta de API'}),
            'groq_api_key': forms.TextInput(attrs={'class': 'form-control font-monospace', 'placeholder': 'Ej: gsk_...'}),
            'resend_api_key': forms.TextInput(attrs={'class': 'form-control font-monospace', 'placeholder': 'Ej: re_...'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'groq_api_key' in self.fields:
            self.fields['groq_api_key'].required = False
        if 'resend_api_key' in self.fields:
            self.fields['resend_api_key'].required = False
        for f in ('whatsapp_verify_token', 'whatsapp_access_token', 'whatsapp_phone_id', 'whatsapp_waba_id', 'whatsapp_app_secret'):
            self.fields[f].required = False
            self.fields[f].widget = forms.TextInput(attrs={'class': 'form-control font-monospace', 'autocomplete': 'off'})

    def _conservar_si_vacio(self, campo):
        """Una clave guardada no se borra por dejar el campo vacío al guardar otros ajustes."""
        nuevo = (self.cleaned_data.get(campo) or '').strip()
        if not nuevo and self.instance and self.instance.pk:
            return getattr(self.instance, campo, '') or ''
        return nuevo

    def clean_resend_api_key(self):
        return self._conservar_si_vacio('resend_api_key')

    def clean_groq_api_key(self):
        return self._conservar_si_vacio('groq_api_key')

    # Las claves de WhatsApp tampoco se borran por guardar con el campo vacío
    def clean_whatsapp_access_token(self):
        return self._conservar_si_vacio('whatsapp_access_token')

    def clean_whatsapp_app_secret(self):
        return self._conservar_si_vacio('whatsapp_app_secret')

    def clean_whatsapp_verify_token(self):
        return self._conservar_si_vacio('whatsapp_verify_token')


class CodigoPromocionalForm(forms.ModelForm):
    """Formulario para crear y editar cupones promocionales"""
    
    class Meta:
        model = CodigoPromocional
        fields = ['codigo', 'descripcion', 'porcentaje_descuento', 'precio_minimo_aplicable', 'activo', 'fecha_inicio', 'fecha_fin']
        widgets = {
            'codigo': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: TALLER5 o presiona Generar'}),
            'descripcion': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Ej: Descuento especial para talleres'}),
            'porcentaje_descuento': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0', 'max': '100'}),
            'precio_minimo_aplicable': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'min': '0'}),
            'activo': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'fecha_inicio': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
            'fecha_fin': forms.DateTimeInput(attrs={'class': 'form-control', 'type': 'datetime-local'}),
        }