Imports System.Data.SqlClient
Imports System.Configuration

Module general

    ' NOTE: change the server name below if your SQL Server instance is different

    ' (e.g. ".\SQLEXPRESS", "(localdb)\MSSQLLocalDB" or "YOURPC\SQLEXPRESS").

    Public Con As New SqlConnection(ConfigurationManager.ConnectionStrings("INVENTORY").ConnectionString)

    Public qry As String

    Public cmd As SqlCommand

    Public dr As SqlDataReader

    Public adp As SqlDataAdapter

    Public ds As DataSet

    Public qty As Integer

    Public pname As String

    Public status As String

    Public currentUser As String = ""

    ' city used for the live weather widget (free Open-Meteo API, no key needed)

    Public Const CityName As String = "Lucknow"

    Public Const CityLat As String = "26.85"

    Public Const CityLon As String = "80.95"

    ' latest USD -> INR rate (filled from the free open.er-api.com service)

    Public usdInr As Double = 0

End Module

