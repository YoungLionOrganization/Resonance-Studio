Name:           younglion-resonance-studio
Version:        0.1.0
Release:        1%{?dist}
Summary:        Local Qt music studio and session command line client
License:        GPL-3.0-only
URL:            https://github.com/YoungLionOrganization/Resonance-Studio
Source0:        %{url}/releases/download/v%{version}/%{name}-v%{version}-source.zip
BuildRequires:  cmake gcc-c++ ninja-build qt6-qtbase-devel qt6-qtmultimedia-devel unzip
Requires:       python3 >= 3.10
Requires:       qt6-qtmultimedia
ExclusiveArch:  x86_64

%description
YoungLion Resonance Studio uses a separate local ACE-Step environment for
generation. Model weights and the inference environment are user-managed.

%prep
echo '27df342d0b01556ed951c130e3b2b00fe5a51064e1c997a0170e646b13c2c5e1  %{SOURCE0}' | sha256sum --check
%autosetup -n %{name}-v%{version}

%build
%cmake -DBUILD_TESTING=OFF
%cmake_build

%install
%cmake_install

%check
QT_QPA_PLATFORM=offscreen %{buildroot}%{_bindir}/resonance-studio --smoke-test
%{buildroot}%{_bindir}/resonance-cli --help
python3 -B %{buildroot}%{_datadir}/resonance-studio/backends/ace_step/local_worker.py </dev/null | grep '"ready"'

%files
%license LICENSE
%{_bindir}/resonance-studio
%{_bindir}/resonance-cli
%{_datadir}/resonance-studio/
